-- NULL 投稿人走同一个管理员种子批次，其余走成员推荐。演示不请求外部站点。
CREATE TEMP TABLE demo_links (
  slug text PRIMARY KEY, login text, board text, age_days int, tags text,
  source text, title text, url text, summary text
) ON COMMIT DROP;
INSERT INTO demo_links VALUES
  ('grid','moss','前端开发',22,'CSS,无障碍','MDN','CSS 网格布局中如何设置轨道尺寸与间距','https://developer.mozilla.org/zh-CN/docs/Web/CSS/CSS_grid_layout','将布局拆成行、列和间距，适合对照窄屏卡片的换行问题。'),
  ('perf','iris','前端开发',4,'性能,监控','MDN','用 Performance API 记录浏览器的性能时间线','https://developer.mozilla.org/zh-CN/docs/Web/API/Performance_API','用自定义标记区分网络请求、数据解析和首屏渲染的耗时。'),
  ('tasks','river','后端工程',20,'Python,并发,性能','Python 文档','从协程到任务，理解 asyncio 的超时与取消','https://docs.python.org/zh-cn/3/library/asyncio-task.html','查看多个协程等待、取消和超时的差异，检查清理逻辑有没有运行。'),
  ('deps','reader','后端工程',9,'FastAPI,接口','FastAPI','用依赖注入统一接口的公共参数','https://fastapi.tiangolo.com/zh/tutorial/dependencies/','把分页参数的校验放在可复用函数中，让路由只关注业务处理。'),
  ('plan','author','数据库',3,'PostgreSQL,性能,索引','PostgreSQL','用 EXPLAIN 读懂 PostgreSQL 的查询执行计划','https://www.postgresql.org/docs/current/using-explain.html','结合扫描节点的行数估算、实际耗时和循环次数，定位慢查询的主要开销。'),
  ('idx','expert','数据库',45,'性能,索引,PostgreSQL','PostgreSQL','PostgreSQL 多列索引的列顺序与扫描范围','https://www.postgresql.org/docs/current/indexes-multicolumn.html','比较不同前导列条件下的索引扫描范围，给复合查询挑选合适的列顺序。'),
  ('tensor','luna','人工智能',38,'PyTorch,性能,GPU','PyTorch','用 PyTorch Profiler 分析训练步骤中的性能瓶颈','https://docs.pytorch.org/tutorials/recipes/recipes/profiler_recipe.html','分别观察主机和设备的时间线，了解一次训练迭代中不同算子的成本。'),
  ('eval','kite','人工智能',15,'评测,检索','scikit-learn','如何根据任务选择分类与排序评测指标','https://scikit-learn.org/stable/modules/model_evaluation.html','从预测目标出发，分清分类、回归和排序任务中指标的用途。'),
  ('build','sail','DevOps 与部署',29,'Docker,性能,部署','Docker','镜像构建时怎样提高依赖层的缓存命中率','https://docs.docker.com/build/cache/optimize/','从构建上下文和复制指令顺序入手，减少依赖没有变化时的重复安装。'),
  ('proxy','cloud','DevOps 与部署',11,'Nginx,部署','NGINX','反向代理如何向上游转发请求头和响应','https://nginx.org/en/docs/http/ngx_http_proxy_module.html','配置转发地址前，先弄懂请求路径和代理头分别在哪里改写。'),
  ('git',NULL,'工程实践',48,'Git,评审','Git','用 git bisect 定位第一次出现回归的提交','https://git-scm.com/docs/git-bisect',NULL),
  ('pw',NULL,'工程实践',17,'Playwright,测试','Playwright','浏览器上下文如何隔离多个用户的登录状态','https://playwright.dev/docs/browser-contexts',NULL);

-- 与已发布条目近似但地址不同。保留四项供现场裁定，另两项展示历史结果。
CREATE TEMP TABLE demo_reviews (
  slug text PRIMARY KEY, url text, suffix text, decision text, note text
) ON COMMIT DROP;
INSERT INTO demo_reviews VALUES
  ('plan','https://www.postgresql.org/docs/18/using-explain.html','','link','核对示例与正文后，作为同一原文的版本地址。'),
  ('idx','https://www.postgresql.org/docs/16/indexes-multicolumn.html','（旧版）','return','请补充旧版本与现行索引行为的差别再提交。'),
  ('tasks','https://docs.python.org/3/library/asyncio-task.html','（英文）',NULL,'英文版便于对照异常类的原名。'),
  ('tensor','https://docs.pytorch.org/tutorials/beginner/profiler.html','（入门）',NULL,'入门教程用不同的计算图演示同一组工具。'),
  ('grid','https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_grid_layout','（英文）',NULL,'想核对轨道术语的英文写法。'),
  ('proxy','https://nginx.org/ru/docs/http/ngx_http_proxy_module.html','（俄文）',NULL,'补充另一种语言的代理模块说明。');
