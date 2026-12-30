-- Only after the isolated database and empty/marked state have been checked.
-- IDs below correspond to insertion order after RESTART IDENTITY.
INSERT INTO members(login,password_hash,registered_at)
SELECT login, %(hash)s, %(t)s - age FROM (VALUES
    ('admin', interval '365 days'), ('moderator','90 days'),
    ('reader1','30 days'), ('reader2','30 days'), ('reader3','30 days'),
    ('rookie','6 days 23:59:59'), ('boundary','7 days'), ('limited','30 days'),
    ('trusted','90 days'), ('muted','30 days'), ('banned','30 days')
) AS accounts(login,age);
INSERT INTO profiles(member_id,nickname) SELECT id,login FROM members;
INSERT INTO member_roles SELECT id,'member' FROM members;
INSERT INTO member_roles VALUES (1,'admin'),(2,'moderator');
INSERT INTO boards(name) VALUES ('后端'),('运维');
INSERT INTO board_grants VALUES (2,1);
INSERT INTO account_restrictions(member_id,operator_id,action,reason,starts_at) VALUES
    (8,1,'throttle','限流样本',%(t)s - interval '1 day'),
    (10,1,'mute','禁言样本',%(t)s - interval '1 day'),
    (11,1,'ban','封禁样本',%(t)s - interval '1 day');

INSERT INTO sources(feed_url,name,protocol,domain,reputation,policy,enabled,default_board_id,interval_minutes,next_run_at) VALUES
    ('https://feeds.example.org/feed.rss','后端周刊','rss','数据库',80,'auto',true,1,60,%(t)s),
    ('https://ops.example.org/feed.atom','运维周刊','atom','数据库',80,'auto',true,2,60,%(t)s),
    ('https://feeds.example.org/low','低分源','rss','数据库',79,'auto',true,1,60,%(t)s),
    ('https://feeds.example.org/review','人工源','rss','数据库',95,'review',true,1,60,%(t)s),
    ('https://feeds.example.org/off','停用源','rss','数据库',100,'auto',false,1,60,%(t)s),
    ('https://feeds.example.org/unassigned','待分配源','rss','数据库',80,'auto',true,NULL,60,%(t)s);

INSERT INTO resources(source_id,created_at) VALUES (1,%(t)s - interval '5 days');
INSERT INTO resource_addresses(normalized_url,resource_id,address_role) VALUES
    ('https://articles.example.org/known',1,'primary'),
    ('https://articles.example.org/alias',1,'alias'),
    ('https://articles.example.org/similar',NULL,'unassigned');
INSERT INTO resource_versions(resource_id,revision,fingerprint,title,summary,author_name,published_at)
    VALUES (1,1,'i2-known','慢查询排查','对照执行计划定位瓶颈。','编辑',%(t)s - interval '5 days');
INSERT INTO posts(author_id,board_id,kind,title,body_markdown,publication_state,feature_state,published_at,updated_at)
SELECT author,board,'article',title,'I2 公开测试正文','public',quality,
       %(t)s - interval '4 days',%(t)s - interval '4 days'
FROM (VALUES (9,1,'窗口外两票','normal'),(3,2,'零票样本','normal'),
             (9,1,'已恢复精选','featured'),(4,2,'待选文章','candidate'),
             (5,2,'旧版精选','featured')) AS items(author,board,title,quality);
INSERT INTO posts(board_id,kind,title,publication_state,resource_id,public_revision,published_at,updated_at)
    VALUES (1,'external','慢查询排查','public',1,1,%(t)s - interval '5 days',%(t)s - interval '5 days');
INSERT INTO vote_submissions(post_id,member_id,direction,eligibility,status,accepted_at)
SELECT post_id,member_id,'positive','regular','effective',%(t)s - delay
FROM (VALUES (1,3,interval '180 seconds'),(1,4,'90 seconds'),
             (3,3,'3 days'),(3,4,'2 days 23 hours'),(3,5,'2 days 22 hours')) AS votes(post_id,member_id,delay);
INSERT INTO featured_candidates(post_id,basis,created_at,closed_at) VALUES
    (3,'三张有效正评',%(t)s - interval '2 days 22 hours',%(t)s - interval '2 days'),
    (4,'高信誉成员提名',%(t)s - interval '1 hour',NULL);
INSERT INTO nominations VALUES (2,9,'有复现实验',%(t)s - interval '1 hour');
INSERT INTO featured_decisions(post_id,candidate_id,operator_id,action,approval_id,reason,decided_at) VALUES
    (3,1,1,'approve',NULL,'步骤完整，实验可复现。',%(t)s - interval '2 days'),
    (3,NULL,NULL,'downrank',NULL,'内部降权说明',%(t)s - interval '1 day'),
    (3,NULL,1,'restore_featured',1,'内部恢复说明',%(t)s - interval '2 hours');

INSERT INTO seed_imports(operator_id,reason,created_at) VALUES (1,%(marker)s,%(t)s - interval '1 hour');
INSERT INTO harvest_runs(source_id,batch_key,status,retry_count,failure,created_at,finished_at) VALUES
    (1,'a1','completed',0,NULL,%(t)s - interval '4 days',%(t)s - interval '4 days'),
    (2,'b1','completed',0,NULL,%(t)s - interval '3 days',%(t)s - interval '3 days'),
    (1,'a2','completed',0,NULL,%(t)s - interval '2 days',%(t)s - interval '2 days'),
    (3,'failed','failed',3,'读取超时',%(t)s - interval '1 hour',%(t)s - interval '1 hour'),
    (1,'known','completed',0,NULL,%(t)s - interval '5 days',%(t)s - interval '5 days');
INSERT INTO candidates(address_id,origin_source_id,title,review_reason,status,resolved_resource_id,created_at) VALUES
    (2,1,'慢查询排查','异址同题','linked',1,%(t)s - interval '4 days'),
    (NULL,1,'索引失效案例','待补原文链接','pending',NULL,%(t)s - interval '2 days'),
    (3,NULL,'慢查询排查','疑似重复','pending',NULL,%(t)s - interval '1 hour');
INSERT INTO candidate_matches(candidate_id,resource_id,similarity,matched_revision)
    VALUES (1,1,1,1),(3,1,1,1);
INSERT INTO harvest_items(run_id,input_key,snapshot) VALUES
    (1,'alias','{"title":"慢查询排查","boardId":"1","originalUrl":"https://articles.example.org/alias"}'),
    (2,'alias','{"title":"慢查询排查","boardId":"2","originalUrl":"https://articles.example.org/alias"}'),
    (3,'alias','{"title":"慢查询排查","boardId":"1","originalUrl":"https://articles.example.org/alias"}'),
    (3,'missing','{"title":"索引失效案例","boardId":"1","source":"后端周刊"}'),
    (5,'known','{"title":"慢查询排查","boardId":"1","originalUrl":"https://articles.example.org/known"}');
INSERT INTO intake_records(member_id,seed_id,run_id,input_key,submitted_data,original_url,
                           address_id,candidate_id,resource_id,initial_outcome,outcome,created_at)
SELECT i.member,i.seed,i.run,i.key,COALESCE(h.snapshot,i.data),
       COALESCE(h.snapshot,i.data)->>'originalUrl',i.address,i.candidate,i.resource,i.initial,i.outcome,
       COALESCE(r.created_at,%(t)s - i.age)
FROM (VALUES
    (1,NULL::bigint,NULL::bigint,1,'alias',NULL::jsonb,2,1,1,'pending','linked',NULL::interval),
    (2,NULL,NULL,2,'alias',NULL,2,1,1,'pending','linked',NULL),
    (3,3,NULL,NULL,'private-key','{"title":"慢查询排查","boardId":"1","originalUrl":"https://articles.example.org/alias","reason":"可复现"}',2,1,1,'pending','linked','60 hours'),
    (4,NULL,NULL,3,'alias',NULL,2,1,1,'pending','linked',NULL),
    (5,NULL,NULL,3,'missing',NULL,NULL,2,NULL,'pending','pending',NULL),
    (6,NULL,1,NULL,'row-1','{"title":"慢查询排查","boardId":"1","originalUrl":"https://articles.example.org/similar"}',3,3,NULL,'pending','pending','1 hour'),
    (7,NULL,NULL,5,'known',NULL,1,NULL,1,'published','published',NULL)
) AS i(n,member,seed,run,key,data,address,candidate,resource,initial,outcome,age)
LEFT JOIN harvest_items h ON (h.run_id,h.input_key)=(i.run,i.key)
LEFT JOIN harvest_runs r ON r.id=i.run ORDER BY i.n;
INSERT INTO intake_decisions VALUES (1,1,'link','确认同一原文',%(t)s - interval '1 day');
INSERT INTO audit_logs(operator_id,task_key,target_kind,target_key,action,before_data,after_data,reason,occurred_at) VALUES
    (1,NULL,'candidate','1','link','{"status":"pending"}','{"status":"linked"}','确认同一原文',%(t)s - interval '1 day'),
    (NULL,'harvest/5','post','6','publish','{}','{"status":"public"}','可信来源通过初筛',%(t)s - interval '5 days');
