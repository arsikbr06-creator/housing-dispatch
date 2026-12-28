PRAGMA foreign_keys = ON;
CREATE TABLE building (
 id INTEGER PRIMARY KEY, address TEXT NOT NULL UNIQUE CHECK(trim(address)<>'')
);
CREATE TABLE unit (
 id INTEGER PRIMARY KEY, building_id INTEGER NOT NULL REFERENCES building(id),
 number TEXT NOT NULL, UNIQUE(building_id,number), UNIQUE(building_id,id)
);
CREATE TABLE ticket (
 id INTEGER PRIMARY KEY,
 building_id INTEGER NOT NULL REFERENCES building(id),
 unit_id INTEGER,
 description TEXT NOT NULL CHECK(trim(description)<>''),
 urgency TEXT NOT NULL CHECK(urgency IN ('NORMAL','EMERGENCY')),
 status TEXT NOT NULL DEFAULT 'NEW' CHECK(status IN ('NEW','ASSIGNED','IN_PROGRESS','RESOLVED','CLOSED')),
 assignee TEXT, location TEXT, repair_result TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(building_id,unit_id) REFERENCES unit(building_id,id),
 CHECK ((status='NEW' AND assignee IS NULL) OR
        (status<>'NEW' AND assignee IS NOT NULL AND length(trim(assignee))>0)),
 CHECK (location IS NULL OR trim(location)<>''),
 CHECK (location IS NULL OR status NOT IN ('RESOLVED','CLOSED') OR length(trim(coalesce(repair_result,'')))>0)
);
CREATE TABLE ticket_event (
 id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES ticket(id),
 status TEXT NOT NULL CHECK(status IN ('NEW','ASSIGNED','IN_PROGRESS','RESOLVED','CLOSED')),
 actor TEXT NOT NULL CHECK(trim(actor)<>''),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ticket_queue ON ticket(building_id,status,urgency,id);
CREATE INDEX ticket_history ON ticket_event(ticket_id,id);
INSERT INTO building VALUES(1,'ул. Садовая, 12'),(2,'ул. Садовая, 14');
INSERT INTO unit VALUES(1,1,'21'),(2,2,'21');
