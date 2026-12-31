-- 仅供 verify.py 在专用空库运行。固定测试编号只对应本脚本的插入顺序。
CREATE FUNCTION pg_temp.reject_sql(statement text, expected text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE statement;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE = expected THEN RETURN; END IF;
        RAISE;
    END;
    RAISE EXCEPTION 'Expected % but accepted %', expected, statement;
END $$;

INSERT INTO members(login,password_hash) VALUES ('author','fixture'),('reader','fixture'),('admin','fixture');
INSERT INTO boards(name) VALUES ('community');
INSERT INTO posts(author_id,board_id,kind,title,publication_state,published_at)
    SELECT 1,1,'question','Q'||n,'public',clock_timestamp() FROM generate_series(1,4) n;
INSERT INTO answers(question_id,answer_no,author_id,body) VALUES (1,1,2,'A'),(1,2,3,'B'),(2,3,2,'C');
SELECT pg_temp.reject_sql('UPDATE posts SET draft_version = 0 WHERE id = 1','23514');
SELECT pg_temp.reject_sql('UPDATE posts SET post_version = 0 WHERE id = 1','23514');
INSERT INTO adoptions(question_id,answer_no) VALUES (1,1);
SELECT pg_temp.reject_sql('INSERT INTO adoptions(question_id,answer_no) VALUES(1,2)','23505');
UPDATE adoptions SET ended_at=clock_timestamp() WHERE question_id=1;
SELECT pg_temp.reject_sql('INSERT INTO adoptions(question_id,answer_no) VALUES(1,3)','23503');
INSERT INTO adoptions(question_id,answer_no) VALUES (1,2);
INSERT INTO adoption_requests VALUES (1,'request-1',1,1,true);
SELECT pg_temp.reject_sql($q$INSERT INTO adoption_requests VALUES(1,'other',2,1,true)$q$,'23503');
SELECT pg_temp.reject_sql($q$INSERT INTO posts(author_id,kind,publication_state) VALUES(1,'article','public')$q$,'23514');

INSERT INTO resources DEFAULT VALUES;
INSERT INTO resource_addresses(normalized_url,resource_id,address_role) VALUES ('https://example.org/1',1,'primary');
SELECT pg_temp.reject_sql($q$INSERT INTO resource_addresses(normalized_url,resource_id,address_role)
    VALUES ('https://example.org/2',1,'primary')$q$,'23505');
INSERT INTO resource_addresses(normalized_url) VALUES ('https://example.org/input');
INSERT INTO candidates(address_id,review_reason) SELECT id,'similar' FROM resource_addresses WHERE normalized_url LIKE '%input';
SELECT pg_temp.reject_sql($q$INSERT INTO candidates(address_id,review_reason)
    SELECT id,'same' FROM resource_addresses WHERE normalized_url LIKE '%input'$q$,'23505');
INSERT INTO candidates(review_reason) VALUES ('missing');
SELECT pg_temp.reject_sql($q$UPDATE candidates SET status='published', resolved_resource_id=1 WHERE address_id IS NULL$q$,'23514');
INSERT INTO resource_versions(resource_id,revision,fingerprint,title) VALUES (1,1,'a','origin');
SELECT pg_temp.reject_sql($q$INSERT INTO posts(kind,board_id,title,resource_id,public_revision,publication_state,published_at)
    VALUES ('external',1,'unknown',1,2,'public',now())$q$,'23503');
INSERT INTO sources(feed_url,name,protocol,domain,interval_minutes) VALUES ('https://example.org/rss','source','rss','tech',60);
UPDATE sources SET default_board_id=1, reputation=79;
UPDATE sources SET reputation=80;
UPDATE sources SET reputation=100;
SELECT pg_temp.reject_sql('UPDATE sources SET reputation=-1','23514');
SELECT pg_temp.reject_sql('UPDATE sources SET reputation=101','23514');
SELECT pg_temp.reject_sql('UPDATE sources SET default_board_id=999','23503');
INSERT INTO harvest_runs(source_id,batch_key) VALUES (1,'batch-1');
INSERT INTO harvest_items VALUES (1,'a','{}'),(1,'b','{}');
INSERT INTO intake_records(run_id,input_key,submitted_data,resource_id,initial_outcome,outcome)
    VALUES (1,'a','{}',1,'linked','linked');
-- 恢复同一批次时只补第二条。
INSERT INTO intake_records(run_id,input_key,submitted_data,resource_id,initial_outcome,outcome)
    SELECT run_id,input_key,snapshot,1,'linked','linked' FROM harvest_items
    ON CONFLICT (run_id,input_key) DO NOTHING;
SELECT pg_temp.reject_sql($q$INSERT INTO intake_records(run_id,member_id,input_key,submitted_data,initial_outcome,outcome)
    VALUES(1,1,'b','{}','failed','failed')$q$,'23514');

INSERT INTO vote_submissions(post_id,member_id,direction,eligibility,status) VALUES (1,1,'positive','regular','pending');
UPDATE vote_submissions SET status='inactive',ended_at=clock_timestamp() WHERE post_id=1;
INSERT INTO vote_submissions(post_id,member_id,direction,eligibility,status) VALUES (1,1,'negative','regular','effective');
SELECT pg_temp.reject_sql($q$INSERT INTO vote_submissions(post_id,member_id,direction,eligibility,status)
    VALUES(1,3,'positive','personal','effective')$q$,'23514');
INSERT INTO featured_candidates(post_id,basis) VALUES (1,'nomination');
SELECT pg_temp.reject_sql($q$INSERT INTO featured_candidates(post_id,basis) VALUES(1,'retry')$q$,'23505');
INSERT INTO featured_lists(publish_key,local_day,is_first) VALUES ('a',current_date,true);
SELECT pg_temp.reject_sql($q$INSERT INTO featured_lists(publish_key,local_day,is_first) VALUES('b',current_date,true)$q$,'23505');
INSERT INTO featured_decisions(post_id,operator_id,action,reason) VALUES (1,3,'approve','approved');
INSERT INTO placements VALUES (1,1,1,'explore',1);
SELECT pg_temp.reject_sql($q$INSERT INTO placements VALUES (1,2,2,'regular',1)$q$,'23503');
SELECT pg_temp.reject_sql($q$INSERT INTO placements VALUES (1,2,1,'regular')$q$,'23505');

INSERT INTO reports(reporter_id,post_id,category,description,evidence)
    SELECT 2,n,'spam','context','snapshot' FROM generate_series(1,3) n;
SELECT pg_temp.reject_sql($q$INSERT INTO moderation_decisions(report_id,operator_id,post_id,kind,action,reason)
    VALUES (1,3,2,'close','hide_post','wrong target')$q$,'23503');
INSERT INTO moderation_decisions(report_id,operator_id,post_id,kind,action,reason)
    VALUES (1,3,1,'close','hide_post','spam');
INSERT INTO moderation_decisions(report_id,prior_id,operator_id,post_id,kind,action,reason)
    SELECT report_id,id,3,post_id,'restore','restore','review' FROM moderation_decisions WHERE report_id=1;
INSERT INTO knowledge_entries(post_id,added_by) VALUES (1,3);
INSERT INTO topics(title,editor_id) VALUES ('topic',3);
INSERT INTO topic_entries VALUES (1,1,1);
SELECT pg_temp.reject_sql('INSERT INTO topic_entries VALUES (1,1,2)','23505');
INSERT INTO notification_events(event_key,kind,object_key) VALUES ('adoption/1','adoption','1');
INSERT INTO inbox_items(event_key,member_id,read_at,archived_at) VALUES ('adoption/1',2,now(),now());
INSERT INTO inbox_items(event_key,member_id) VALUES ('adoption/1',2) ON CONFLICT DO NOTHING;

DO $$
BEGIN
    IF (SELECT count(*) FROM intake_records WHERE run_id=1) <> 2
       OR (SELECT count(*) FROM adoptions WHERE ended_at IS NULL) <> 1
       OR (SELECT count(*) FROM vote_submissions WHERE ended_at IS NULL) <> 1
       OR (SELECT count(*) FROM moderation_decisions WHERE report_id=1) <> 2
       OR (SELECT count(*) FROM inbox_items) <> 1
       OR NOT EXISTS (SELECT FROM inbox_items WHERE read_at IS NOT NULL AND archived_at IS NOT NULL)
    THEN RAISE EXCEPTION 'Recovery, current selection, decision history or inbox replay failed';
    END IF;
END $$;
