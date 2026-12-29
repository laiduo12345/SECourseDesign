-- 只检查初始状态。使用 --verify 时整个事务为 READ ONLY。
WITH visible AS (SELECT * FROM posts WHERE publication_state='public'),
counts AS (
  SELECT b.name, count(p.id) AS n FROM boards b LEFT JOIN visible p ON p.board_id=b.id GROUP BY b.name
)
SELECT
  (SELECT count(*) FROM roles) AS roles,
  (SELECT count(*) FROM members) AS accounts,
  (SELECT count(*) FROM members JOIN profiles ON member_id=id WHERE password_hash LIKE '$argon2id$%') AS members,
  (SELECT count(DISTINCT password_hash) FROM members) AS distinct_hashes,
  (SELECT count(*) FROM member_roles WHERE role_code='member') AS ordinary_members,
  (SELECT jsonb_object_agg(m.login,r.role_code) FROM member_roles r JOIN members m ON m.id=r.member_id
   WHERE r.role_code<>'member') AS staff,
  (SELECT count(*) FROM account_restrictions r JOIN members m ON m.id=r.member_id
   WHERE m.login='restricted' AND r.action='throttle' AND now() BETWEEN r.starts_at AND r.ends_at) AS throttled,
  (SELECT count(*) FROM board_grants g JOIN boards b ON g.board_id=b.id
     JOIN members m ON m.id=g.member_id JOIN member_roles r ON r.member_id=m.id
     WHERE m.login='moderator' AND b.name='数据库' AND r.role_code='moderator') AS scoped_grant,
  (SELECT count(*) FROM board_grants) AS grants,
  (SELECT count(*) FROM counts) AS boards,
  (SELECT jsonb_object_agg(name,n) FROM counts) AS per_board,
  (SELECT count(DISTINCT tag_id) FROM post_tags t JOIN visible p ON p.id=t.post_id) AS tags,
  (SELECT count(*) FROM visible) AS public,
  (SELECT count(*) FROM visible WHERE kind='article') AS articles,
  (SELECT count(*) FROM visible WHERE kind='discussion') AS discussions,
  (SELECT count(*) FROM visible WHERE kind='question') AS questions,
  (SELECT count(*) FROM visible p JOIN resource_versions v
   ON (p.resource_id,p.public_revision)=(v.resource_id,v.revision) WHERE kind='external') AS external,
  (SELECT count(*) FROM posts WHERE publication_state='draft') AS drafts,
  (SELECT count(*) FROM posts p JOIN members m ON p.author_id=m.id
   WHERE p.title LIKE '雾松游标%' AND p.publication_state='draft' AND p.board_id IS NULL AND m.login='author') AS incomplete,
  (SELECT count(*) FROM visible p JOIN post_tags t ON p.id=t.post_id
   JOIN tags s ON t.tag_id=s.id WHERE s.name='性能') AS performance_tag,
  (SELECT count(*) FROM comments) AS comments,
  (SELECT count(*) FROM comments WHERE parent_id IS NOT NULL) AS replies,
  (SELECT count(*) FROM answers) AS answers,
  (SELECT count(*) FROM visible p WHERE kind='question' AND NOT EXISTS
     (SELECT FROM answers a WHERE a.question_id=p.id)) AS unanswered,
  (SELECT count(*) FROM adoptions WHERE ended_at IS NULL) AS adopted,
  (SELECT count(*) FROM adoptions WHERE ended_at IS NOT NULL) AS replaced,
  (SELECT count(*) FROM resource_addresses WHERE address_role='primary') AS originals,
  (SELECT count(*) FROM resource_addresses WHERE address_role='alias') AS aliases,
  (SELECT count(*) FROM intake_records WHERE outcome='linked') AS linked,
  (SELECT count(DISTINCT resource_id) FROM intake_records WHERE outcome='linked') AS linked_targets,
  (SELECT count(*) FROM intake_records WHERE outcome='returned') AS returned,
  (SELECT count(*) FROM intake_records r JOIN members m ON r.member_id=m.id
   WHERE m.login='reader' AND r.outcome='published') AS reader_publications,
  (SELECT count(*) FROM candidates WHERE status='pending') AS pending,
  (SELECT count(DISTINCT c.id) FROM candidates c JOIN candidate_matches cm ON cm.candidate_id=c.id
   JOIN intake_records r ON r.candidate_id=c.id
   WHERE c.status='pending' AND r.outcome='pending' AND cm.similarity>=0.8) AS matched,
  (SELECT count(*) FROM candidate_drafts d JOIN posts p ON p.id=d.draft_id
   WHERE p.publication_state='pending') AS submitted_drafts,
  (SELECT count(*) FROM reports) AS reports,
  (SELECT count(*) FROM reports WHERE status='accepted') AS open_reports,
  (SELECT count(*) FROM comments c JOIN moderation_decisions d ON c.id=d.comment_id
   JOIN audit_logs a ON a.target_key=c.id::text AND a.target_kind='comment' AND a.action=d.action
   WHERE c.hidden AND d.action='hide_comment') AS restorable,
  (SELECT count(*) FROM inbox_items) AS notices,
  (SELECT count(DISTINCT CASE WHEN archived_at IS NOT NULL THEN 'archive'
                    WHEN read_at IS NULL THEN 'unread' ELSE 'read' END)
   FROM inbox_items i JOIN members m ON i.member_id=m.id WHERE m.login='reader') AS reader_states;
