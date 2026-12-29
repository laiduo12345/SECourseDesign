-- Python 已为每人生成独立盐的 Argon2 散列。角色定义来自迁移。
INSERT INTO members(login, password_hash, registered_at)
SELECT login, password_hash, now() - make_interval(days => age_days)
FROM demo_people ORDER BY login;

INSERT INTO profiles(member_id,nickname,bio,tech_stack)
SELECT m.id,d.nickname,d.bio,d.stack FROM demo_people d JOIN members m USING(login);

INSERT INTO member_roles SELECT id,'member' FROM members;
INSERT INTO member_roles SELECT id,login FROM members WHERE login IN ('admin','moderator');
INSERT INTO board_grants
SELECT m.id,b.id FROM members m CROSS JOIN boards b
WHERE m.login='moderator' AND b.name='数据库';

INSERT INTO account_restrictions(member_id,operator_id,action,reason,starts_at,ends_at)
SELECT m.id,a.id,'throttle','短时间重复提交相同内容，暂时限制外链推荐。',now()-interval '1 day',now()+interval '30 days'
FROM members m CROSS JOIN members a WHERE m.login='restricted' AND a.login='admin';

INSERT INTO audit_logs(operator_id,target_kind,target_key,action,before_data,after_data,reason,occurred_at)
SELECT operator_id,'member',member_id::text,action,'{}',jsonb_build_object('endsAt',ends_at),reason,starts_at
FROM account_restrictions;
