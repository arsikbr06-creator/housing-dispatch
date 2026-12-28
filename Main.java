import java.util.*;

public class Main {
    enum Status { NEW, ASSIGNED, IN_PROGRESS, RESOLVED, CLOSED }
    record Event(Status status, String actor) {}

    abstract static class Ticket {
        final long id;
        final String description;
        private Status status = Status.NEW;
        private final List<Event> events = new ArrayList<>();

        Ticket(long id, String description) {
            if (description.isBlank()) throw new IllegalArgumentException();
            this.id = id;
            this.description = description;
            events.add(new Event(status, "dispatcher"));
        }

        abstract boolean emergency();

        List<Event> history() { return List.copyOf(events); }

        void transition(Status expected, Status target, String actor) {
            if (actor.isBlank() || expected != status || target.ordinal() != status.ordinal()+1)
                throw new IllegalArgumentException();
            status = target;
            events.add(new Event(status, actor));
        }
    }

    static class Emergency extends Ticket {
        Emergency(long id, String text) { super(id, text); }
        boolean emergency() { return true; }
    }

    static class Normal extends Ticket {
        Normal(long id, String text) { super(id, text); }
        boolean emergency() { return false; }
    }

    interface Repository {
        void add(Ticket ticket);
        Ticket find(long id);
    }

    static class MemoryRepository implements Repository {
        private final Map<Long,Ticket> data = new HashMap<>();
        public void add(Ticket t) {
            if (data.putIfAbsent(t.id,t) != null) throw new IllegalArgumentException();
        }
        public Ticket find(long id) { return data.get(id); }
    }

    static class Dispatcher {
        final Repository repo = new MemoryRepository();
        final Queue<Long> emergency = new ArrayDeque<>(), normal = new ArrayDeque<>();
        void add(Ticket t) {
            repo.add(t);
            (t.emergency() ? emergency : normal).add(t.id);
        }
        Long assign() {
            Queue<Long> q = emergency.isEmpty() ? normal : emergency;
            if (q.isEmpty()) return null;
            repo.find(q.element()).transition(Status.NEW,Status.ASSIGNED,"dispatcher");
            return q.remove();
        }
    }

    public static void main(String[] args) {
        Dispatcher d = new Dispatcher();
        d.add(new Normal(1,"Light"));
        d.add(new Emergency(2,"Leak"));
        d.add(new Emergency(3,"Smoke"));
        try { d.add(new Normal(1,"Duplicate")); throw new AssertionError(); }
        catch (IllegalArgumentException expected) {}
        if (d.assign()!=2 || d.assign()!=3 || d.assign()!=1 || d.assign()!=null)
            throw new AssertionError();
        Ticket t = d.repo.find(2);
        try { t.transition(Status.ASSIGNED,Status.CLOSED,"engineer"); throw new AssertionError(); }
        catch (IllegalArgumentException expected) {}
        if (t.history().size()!=2) throw new AssertionError();
        System.out.println("Java FIFO + duplicate + transition OK");
    }
}
