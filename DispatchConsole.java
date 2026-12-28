import java.nio.file.*;
import java.sql.*;
import java.util.*;
import static java.lang.System.out;

public class DispatchConsole {
    interface Repository {
        long add(String urgency, String place, String text) throws SQLException;
        Long assign(String worker) throws SQLException;
        void move(long id,String old,String target,String actor,String result) throws SQLException;
    }
    interface Work<T> { T run() throws SQLException; }

    static class SqliteRepository implements Repository {
        final Connection db;

        SqliteRepository(Connection db) throws SQLException {
            this.db = db;
            try (var s = db.createStatement()) { s.execute("PRAGMA foreign_keys=ON"); }
        }

        <T> T transaction(Work<T> work) throws SQLException {
            db.setAutoCommit(false);
            try {
                T value = work.run();
                db.commit();
                return value;
            } catch (SQLException | RuntimeException e) {
                db.rollback();
                throw e;
            } finally { db.setAutoCommit(true); }
        }

        void event(long id,String status,String actor) throws SQLException {
            if (actor.isBlank()) throw new IllegalArgumentException("Empty actor");
            try (var s = db.prepareStatement(
                    "INSERT INTO ticket_event(ticket_id,status,actor) VALUES(?,?,?)")) {
                s.setLong(1,id);
                s.setString(2,status);
                s.setString(3,actor);
                s.executeUpdate();
            }
        }

        public long add(String urgency,String place,String text) throws SQLException {
            if (text.isBlank() || place != null && place.isBlank())
                throw new IllegalArgumentException("Empty description or location");
            return transaction(() -> {
                long id;
                try (var s = db.prepareStatement("""
                        INSERT INTO ticket(building_id,urgency,location,description)
                        VALUES(1,?,?,?) RETURNING id""")) {
                    s.setString(1,urgency);
                    s.setString(2,place);
                    s.setString(3,text);
                    try (var r = s.executeQuery()) { r.next(); id = r.getLong(1); }
                }
                event(id,"NEW","dispatcher");
                return id;
            });
        }

        public Long assign(String worker) throws SQLException {
            if (worker.isBlank()) throw new IllegalArgumentException("Empty assignee");
            return transaction(() -> {
                Long id = null;
                try (var s = db.prepareStatement("""
                        UPDATE ticket SET status='ASSIGNED', assignee=?
                        WHERE id=(SELECT id FROM ticket WHERE building_id=1 AND status='NEW'
                        ORDER BY (urgency='EMERGENCY') DESC, id LIMIT 1)
                        RETURNING id""")) {
                    s.setString(1,worker);
                    try (var r = s.executeQuery()) { if (r.next()) id = r.getLong(1); }
                }
                if (id != null) event(id,"ASSIGNED","dispatcher");
                return id;
            });
        }

        public void move(long id,String old,String target,String actor,String result) throws SQLException {
            var next = Map.of("ASSIGNED","IN_PROGRESS","IN_PROGRESS","RESOLVED","RESOLVED","CLOSED");
            if (!target.equals(next.get(old)) || result != null && result.isBlank())
                throw new IllegalArgumentException("Invalid transition or result");
            transaction(() -> {
                try (var s = db.prepareStatement("""
                        UPDATE ticket SET status=?,repair_result=coalesce(?,repair_result)
                        WHERE id=? AND status=? AND building_id=1""")) {
                    s.setString(1,target);
                    s.setString(2,result);
                    s.setLong(3,id);
                    s.setString(4,old);
                    if (s.executeUpdate()!=1) throw new SQLException("Unknown ticket or stale status");
                }
                event(id,target,actor);
                return null;
            });
        }

        void show(long id) throws SQLException {
            try (var s = db.prepareStatement("""
                    SELECT status,coalesce(assignee,'-'),description,location,repair_result
                    FROM ticket WHERE id=? AND building_id=1""")) {
                s.setLong(1,id);
                try (var r = s.executeQuery()) {
                    if (!r.next()) throw new SQLException("Unknown ticket");
                    out.printf("TICKET %d %s %s %s%n",id,r.getString(1),r.getString(2),r.getString(3));
                    if (r.getString(4)!=null) out.println("PLACE "+r.getString(4));
                    if (r.getString(5)!=null) out.println("RESULT "+r.getString(5));
                }
            }
            try (var s = db.prepareStatement(
                    "SELECT status,actor FROM ticket_event WHERE ticket_id=? ORDER BY id")) {
                s.setLong(1,id);
                try (var r = s.executeQuery()) {
                    while (r.next()) out.println("EVENT "+r.getString(1)+" "+r.getString(2));
                }
            }
        }

        void list(String worker) throws SQLException {
            int count = 0;
            try (var s = db.prepareStatement("""
                    SELECT id,status,urgency,coalesce(assignee,'-'),coalesce(location,'-'),description
                    FROM ticket WHERE building_id=1 AND status<>'CLOSED'
                    AND (? IS NULL OR assignee=?) ORDER BY id""")) {
                s.setString(1,worker);
                s.setString(2,worker);
                try (var r = s.executeQuery()) {
                    while (r.next()) {
                        out.printf("OPEN %d %s %s %s | %s | %s%n",r.getLong(1),r.getString(2),
                                r.getString(3),r.getString(4),r.getString(5),r.getString(6));
                        count++;
                    }
                }
            }
            out.println("TOTAL "+count);
        }
    }

    public static void main(String[] a) {
        try (var db = DriverManager.getConnection("jdbc:sqlite:"+a[0])) {
            var repo = new SqliteRepository(db);
            int size = switch (a[1]) {
                case "init" -> 2;
                case "assign","show" -> 3;
                case "add" -> 4;
                case "add-at","resolve" -> 5;
                case "move" -> 6;
                case "list" -> a.length==3 ? 3 : 2;
                default -> -1;
            };
            if (a.length!=size) throw new IllegalArgumentException("See README.md");
            switch (a[1]) {
                case "init" -> {
                    String sql = Files.readString(Path.of("schema.sql"));
                    repo.transaction(() -> {
                        try (var s = db.createStatement()) {
                            for (String part : sql.split(";")) if (!part.isBlank()) s.execute(part);
                        }
                        return null;
                    });
                    out.println("READY");
                }
                case "add" -> out.println("NEW "+repo.add(a[2],null,a[3]));
                case "add-at" -> out.println("NEW "+repo.add(a[2],a[3],a[4]));
                case "assign" -> {
                    Long id = repo.assign(a[2]);
                    out.println(id==null ? "EMPTY" : "ASSIGNED "+id+" "+a[2]);
                }
                case "move" -> {
                    repo.move(Long.parseLong(a[2]),a[3],a[4],a[5],null);
                    out.println(a[4]+" "+a[2]);
                }
                case "resolve" -> {
                    repo.move(Long.parseLong(a[2]),"IN_PROGRESS","RESOLVED",a[3],a[4]);
                    out.println("RESOLVED "+a[2]);
                }
                case "show" -> repo.show(Long.parseLong(a[2]));
                case "list" -> repo.list(a.length==3 ? a[2] : null);
            }
        } catch (Exception e) {
            System.err.println("ERROR "+e.getMessage());
            System.exit(1);
        }
    }
}
