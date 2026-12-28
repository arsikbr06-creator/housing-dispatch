BEGIN;
INSERT INTO ticket(id,building_id,unit_id,description,urgency,location) VALUES
(1,1,NULL,'Нет освещения','NORMAL','Подъезд № 1'),
(2,1,1,'Протечка на стояке','EMERGENCY','Стояк № 2'),
(3,1,NULL,'Задымление','EMERGENCY','Общий коридор');
INSERT INTO ticket_event(id,ticket_id,status,actor) VALUES
(1,1,'NEW','dispatcher'),(2,2,'NEW','dispatcher'),(3,3,'NEW','dispatcher');
COMMIT;
