-- 仅在已完成 Alembic 迁移的空演示库内运行。所有 demo_* 临时表随事务释放。
INSERT INTO boards(name) VALUES
  ('前端开发'), ('后端工程'), ('数据库'), ('人工智能'), ('DevOps 与部署'), ('工程实践');

CREATE TEMP TABLE demo_people (
  login text PRIMARY KEY, nickname text, stack text, bio text, age_days int, password_hash text
) ON COMMIT DROP;

INSERT INTO demo_people(login, nickname, stack, bio, age_days) VALUES
  ('admin','社区管理员','DevForum / 运营','维护社区规则，整理各板块推荐的优质原文。',360),
  ('moderator','数据库版主','PostgreSQL / SQL','负责数据库板块，欢迎附上脱敏的执行计划。',280),
  ('author','林序','Python / PostgreSQL','写服务端，也记录那些从慢日志追到源码的夜晚。',200),
  ('reader','陈默','Vue / TypeScript','正在把一个课程项目从单页原型做成多人社区。',180),
  ('expert','周远','PostgreSQL / Linux','喜欢用最小复现回答并发和事务问题。',320),
  ('asker','苏禾','FastAPI / SQL','负责小组的接口联调，习惯追问边界条件。',120),
  ('newbie','初学者小许','HTML / CSS','刚学会搭静态页，准备尝试第一次完整提交。',2),
  ('restricted','程桐','脚本自动化','在练习为重复任务编写小工具。',110),
  ('moss','苔青','CSS / Vue','关心小屏体验和键盘操作。',98),
  ('river','江临','Go / Redis','专注消息队列和缓存一致性。',150),
  ('luna','许月','Python / PyTorch','用一张显卡做检索与排序实验。',167),
  ('sail','叶帆','Docker / Nginx','负责把本机原型搬上测试环境。',153),
  ('stone','石川','C++ / Linux','拆解网络延迟，收集可重复的基准。',104),
  ('pine','松音','Git / pytest','相信好用例可以替后来人节省时间。',212),
  ('iris','南星','JavaScript / SVG','在浏览器里做可访问的数据可视化。',115),
  ('sun','向阳','Java / Kafka','维护订单事件和异步处理服务。',146),
  ('kite','风筝','Python / NLP','关注标注差异、分词和评测方法。',184),
  ('cloud','白云','Kubernetes / Prometheus','值班时会给告警补上排查入口。',135),
  ('maple','枫桥','Rust / SQL','在整理数据迁移和故障恢复笔记。',118),
  ('rain','时雨','Playwright / CI','喜欢把线上问题缩成一条回归用例。',123);
