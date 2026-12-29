-- slug 只用于同一事务中的跨文件引用，不写入产品的 URL。
CREATE TEMP TABLE demo_posts (
  slug text PRIMARY KEY, board text, login text, kind text, age_days int,
  tags text, title text UNIQUE, body text, post_id bigint
) ON COMMIT DROP;
INSERT INTO demo_posts(slug,board,login,kind,age_days,tags,title,body) VALUES
  ('fe1', '前端开发', 'moss', 'article', 3, 'Vue,性能,缓存', '切换标签后列表为什么又请求了一遍', '切到详情再回列表，网络面板里总能看到两次相同请求。一次来自挂载钩子，另一次来自立即执行的监听器。

```ts
watch(query, loadPage, { immediate: true })
```

我删掉挂载里的调用，只在筛选条件发生变化时清空旧页。返回键的滚动位置也能保住了。'),
  ('fe2', '前端开发', 'iris', 'article', 19, 'CSS,性能,无障碍', '用网格布局解决小屏筛选栏溢出', '最窄的一列是标签，长英文名字会撑开整个网格。先允许中间列收缩，再对正文换行。

```css
.filters { grid-template-columns: auto minmax(0, 1fr); }
.tag { overflow-wrap: anywhere; }
```

最后把浏览器放大到两倍，用键盘走一遍筛选按钮。'),
  ('fe3', '前端开发', 'reader', 'article', 32, 'TypeScript,测试,接口', '把接口返回值从 unknown 收窄到列表项', '联调时接口把空数组改成了空对象，类型断言没能拦住它。现在先确认外层是数组，再逐条校验编号和标题。

```ts
if (!Array.isArray(data)) throw Error(''列表格式有误'')
```

异常页保留筛选条件，便于修复后重试。'),
  ('fe4', '前端开发', 'reader', 'discussion', 10, '性能,无障碍', '无限滚动和下一页按钮，你更喜欢哪个', '查旧帖时我常需要返回某一页。自动加载很顺手，但键盘很难到达页脚。大家会怎样兼顾连续阅读和精确定位？'),
  ('fe5', '前端开发', 'moss', 'discussion', 44, 'Vue,测试', '组件测试应该关心内部状态吗', '把表单改成组合式函数后，十几条读取内部字段的测试全红了，用户能看到的结果倒是没变。你们通常在哪一层断言？'),
  ('fe6', '前端开发', 'asker', 'question', 6, 'Vue,性能,并发', '快速输入时搜索结果总跳回上一个词，怎么处理', '先搜「索引」，再改为「索引扫描」。第二个请求先返回，过了一会页面却又只剩第一次的结果。已经做了防抖，还缺哪一步？'),
  ('fe7', '前端开发', 'iris', 'question', 22, 'CSS,无障碍', '弹窗关闭后焦点怎么回到原按钮', '列表的每一行都能打开对话框。关闭后按 Tab 会从页头重新开始，删除该行时触发按钮还会消失。适合把焦点交给谁？'),
  ('fe8', '前端开发', 'reader', 'question', 1, 'TypeScript,缓存', '离线时怎样标出尚未同步的编辑', '编辑器会把内容存在本地。断网期间继续输入，恢复连接后可能已有别的设备保存了新版。怎样让用户一眼区分本地改动和服务器版本？'),
  ('be1', '后端工程', 'author', 'article', 2, 'FastAPI,接口,并发', '重试发布时怎样避免多出一篇帖子', '有次接口完成写入后连接中断，客户端重试又生成了新帖。排查发现请求键是在发送时临时生成的。

## 修改流程

1. 用户确认提交时生成请求键。
2. 同一份内容重试沿用原键。
3. 服务端把业务结果与请求键放进同一事务。

内容发生变化时，提示用户核对后再提交。'),
  ('be2', '后端工程', 'river', 'article', 14, 'Redis,缓存,性能', '把热点缓存的过期时间错开', '每到整点数据库连接池就告急。我们以分钟为单位画出过期键数量，峰值与请求等待完全重叠。

```python
ttl = 600 + random.randint(0, 90)
```

对可以短暂延迟刷新的条目加入抖动，另把热门键放进单独的预热队列。'),
  ('be3', '后端工程', 'sun', 'article', 30, '消息队列,并发,测试', '订单回调乱序时我如何重放事件', '日志里先到的是支付成功，后到的却是创建订单。按接收时间覆盖后，订单重新变成待支付。

我把同一订单的三个事件保存为固定输入，排列出六种到达顺序，验证终态一致，并记录被跳过的旧版本。'),
  ('be4', '后端工程', 'stone', 'article', 54, 'Python,性能,日志', '从一次慢请求拆出连接池等待', '请求总耗时接近两秒，SQL 日志只有十几毫秒。我把计时点提前到借连接之前。

```text
pool_wait=1840ms query=17ms encode=3ms
```

最后发现导出任务遍历文件时仍占着连接。分批取出数据后及时归还，查询本身没有变化。'),
  ('be5', '后端工程', 'river', 'discussion', 27, '接口,性能,缓存', '列表接口需要始终返回总数吗', '翻到最后一页的用户很少，精确计数却成了最慢的一条查询。考虑只返回下一页游标，导出页面再单独算总数。哪些场景会受影响？'),
  ('be6', '后端工程', 'sun', 'discussion', 42, '消息队列,日志', '失败消息应该在什么时候转人工', '我们对临时连接异常做三次重试，格式错误直接记录原因。最近遇到依赖方配置迟迟未生效，重试次数怎么定比较合适？'),
  ('be7', '后端工程', 'rain', 'discussion', 17, '测试,接口', '接口示例要不要和回归用例共用一份', '文档里的返回示例已经少了两个字段，前端按示例写出来才发现。大家会在流水线里检查文档中的请求和响应吗？'),
  ('be8', '后端工程', 'asker', 'question', 9, 'FastAPI,Python,性能', '异步接口里读大文件为什么拖慢其他请求', '上传功能改成异步函数后，下载大文件期间健康检查仍然很慢。文件是分块读取的，压缩也在同一函数里完成。应该先查哪里？'),
  ('be9', '后端工程', 'reader', 'question', 37, 'Redis,缓存,并发', '更新资料后旧昵称偶尔又出现了', '写库成功后已删除缓存，下一次查询理应读到新昵称。并发压测时仍会出现短暂回退，怎样记录这个过程？'),
  ('be10', '后端工程', 'moss', 'question', 48, '接口,测试', '怎样区分表单字段被清空和未提交', 'PATCH 接口把空字符串和缺省字段都当作不更新，导致用户删不掉简介。服务端应该怎样约定清空动作？'),
  ('db1', '数据库', 'author', 'article', 1, 'PostgreSQL,索引,性能', '联合索引建好了，为什么还在排序', '首页按板块查最新文章，发布时间相同的帖子偶尔会换位置。我先给排序补上编号，再对齐索引列。

```sql
SELECT id, title FROM posts
WHERE board_id = 3 AND publication_state = ''public''
ORDER BY published_at DESC, id DESC LIMIT 20;
```

对照执行计划时，重点看扫描行数、额外排序和缓冲区命中。只看有没有索引扫描，很容易错过真正的开销。'),
  ('db2', '数据库', 'expert', 'article', 12, 'PostgreSQL,并发,事务,性能', '用两条会话复现锁等待', '先在一个连接里更新一行但不提交，再用另一条连接修改相同行。第三个窗口查询阻塞关系。

```sql
SELECT pid, pg_blocking_pids(pid)
FROM pg_stat_activity WHERE wait_event_type = ''Lock'';
```

实验后记得回滚两个事务，重新观察等待列表。'),
  ('db3', '数据库', 'maple', 'article', 34, 'SQL,迁移,测试', '给已有数据的表补唯一约束', '上线前先按业务键分组，把重复记录和引用它们的外键一起导出。保留哪一行由业务确认，回填引用后再建唯一约束。

```sql
SELECT slug, count(*) FROM topics
GROUP BY slug HAVING count(*) > 1;
```

演练时还要覆盖迁移过程中新的写入。'),
  ('db4', '数据库', 'author', 'article', 58, 'PostgreSQL,性能,日志', '慢查询复盘里最有用的三组数字', '我在排查单条报表时记录了三组数字。

- 估算行数与实际行数
- 每个节点的循环次数
- 缓冲区命中和读取页数

某次内层扫描只用了很短时间，却重复了几千次。把总开销摊回循环以后，优先级就很清楚了。'),
  ('db5', '数据库', 'maple', 'discussion', 25, '索引,性能,SQL', '低选择性的状态列值得单独建索引吗', '表里绝大多数任务都完成了，后台只需要找少量待处理项。你们更偏向按状态建索引，还是仅为未完成任务维护部分索引？'),
  ('db6', '数据库', 'author', 'discussion', 7, '事务,迁移', '数据订正要不要附可逆脚本', '一次昵称订正只影响几十行，但应用仍会收到用户的新修改。直接把旧值整批写回去可能覆盖用户刚保存的内容。你会怎样设计回退？'),
  ('db7', '数据库', 'asker', 'question', 2, 'PostgreSQL,索引,性能', '翻页时重复看到上一页最后一条，游标该怎么写', '同一秒发了好几篇文章，只按发布时间倒序。下一页用小于等于会重复，用严格小于又漏帖子。

```sql
WHERE published_at <= :last_time
ORDER BY published_at DESC
```

如果要保留同一时刻的全部结果，需要把什么放进游标？'),
  ('db8', '数据库', 'asker', 'question', 11, 'PostgreSQL,事务,并发', '并发修改同一份草稿，如何提示版本冲突', '两个标签页都从第 4 版开始，后保存的窗口覆盖了先保存的修改。希望在保留本地内容的前提下提示用户，应该在哪一步比较版本？'),
  ('db9', '数据库', 'reader', 'question', 46, 'SQL,性能,索引', '为什么给时间列套函数后扫描行数明显增多', '按自然日统计时我对时间列做了日期转换。明明已有按时间排序的索引，计划里还是读取了大量无关行，有没有更合适的范围写法？'),
  ('db10', '数据库', 'pine', 'question', 4, '迁移,测试,PostgreSQL', '给历史数据补默认值怎样验证没有遗漏', '迁移分批补齐时区字段，少数账号没有任何访问记录可供推断。准备把它们放进人工确认清单，怎样在重跑时验证清单没有漏项？'),
  ('ai1', '人工智能', 'luna', 'article', 5, '检索,性能,评测', '检索服务换模型前先固定一份问题集', '新模型上线后热门问题命中率提高，罕见错误码却更难搜了。把问题分为完整句子、短关键词和错误码三组后，变化才看得清。

每次实验固定候选文档版本，保存命中位置和耗时。对同一条问题做前后对照，方便定位回退。'),
  ('ai2', '人工智能', 'kite', 'article', 23, '分词,Python,检索', '技术帖分词如何保留带符号的名字', '清洗标点时 C++ 和 C 被合并了。我们从查询日志里挑出带加号、连字符和版本号的名字，先做词表匹配再分词。

```python
cases = [''C++'', ''node.js'', ''python3.13'']
```

每次修改规则都检查这些词的召回结果。'),
  ('ai3', '人工智能', 'luna', 'article', 39, 'PyTorch,性能,GPU', '显存明明够，推理批次为什么还会溢出', '单条请求都能跑通，混合长短文本后峰值显存明显提高。记录每批最长序列，发现短输入被补到了整批最大长度。

我改成按长度分桶，同时限制每批总词元数。等待过久的请求独立发出，避免长文本一直排在后面。'),
  ('ai4', '人工智能', 'kite', 'discussion', 16, '评测,测试', '两位标注者给出相反结论时如何复核', '同一个问答，有人认为结论对就算通过，也有人要求命令能直接运行。我想把正确性和可操作性拆开，大家怎么记录分歧？'),
  ('ai5', '人工智能', 'stone', 'discussion', 52, '性能,GPU,日志', '首字延迟和整段耗时应该同时展示吗', '一次流式输出很快出现了第一个字，但后面每个词都要等。只看总耗时又会忽略长时间空白。大家的面板还会展示哪些指标？'),
  ('ai6', '人工智能', 'reader', 'question', 15, '检索,评测', '检索结果里同一篇文章占了前三名怎么办', '按小节切分后，同一篇长文的三个段落都排在最前面。读者想先看到不同的文章，也希望点开时直接定位相关段落。'),
  ('ai7', '人工智能', 'asker', 'question', 29, 'PyTorch,性能,GPU', '用普通计时器测 GPU 推理为什么结果很小', '计时只包住了模型调用，结果拷回主机时却要等很久。我想单独测设备执行时间，应该把同步点放在哪里？'),
  ('ai8', '人工智能', 'iris', 'question', 41, '评测,检索', '相同分数的检索结果如何稳定排序', '复测时发现前十条的最后一个位置会随机变化，几个候选的分数相同。想让离线评测可重复，同时不人为优待某个来源。'),
  ('ops1', 'DevOps 与部署', 'sail', 'article', 8, 'Docker,部署,测试', '容器启动了，接口为什么还连不上数据库', '第一次启动常常报连接失败，手动重启又好了。原来容器正在执行初始化脚本，应用已经开始连接。

```yaml
depends_on:
  db:
    condition: service_healthy
```

把首次启动和运行期断线分开测试，后者还需要应用自行恢复连接。'),
  ('ops2', 'DevOps 与部署', 'cloud', 'article', 26, 'Nginx,性能,日志', '把代理耗时和上游耗时放进同一行日志', '静态页面很快，部分接口却偶尔要等几秒。我们同时记录请求总时间、上游连接时间和响应时间，并按请求编号关联服务端日志。

```text
request=2.83 upstream=0.12 connect=0.01
```

差值较大时，再结合响应大小和客户端传输速度检查。'),
  ('ops3', 'DevOps 与部署', 'sail', 'article', 50, 'Docker,性能,CI', '让依赖安装层在日常构建中命中缓存', '之前每改一行页面都要重装依赖。把依赖清单和源码分开复制后，修改页面只会重跑后面的构建步骤。

```dockerfile
COPY package*.json ./
RUN npm ci
COPY . .
```

比较构建日志时分别记录冷缓存和热缓存。'),
  ('ops4', 'DevOps 与部署', 'cloud', 'discussion', 21, '监控,性能,日志', '告警面板的第一屏应该放什么', '我希望值班同学打开面板就能判断影响范围。现在第一行放请求量、错误率和高分位延迟，下面再按接口拆开。还需要哪些信息？'),
  ('ops5', 'DevOps 与部署', 'rain', 'question', 13, '部署,Docker,测试', '重建服务后怎样确认挂载的还是原数据卷', '演练里重建容器后能正常访问首页，但怎么证明数据库不是重新初始化的？想找一个不依赖容器名的检查方法。'),
  ('ops6', 'DevOps 与部署', 'pine', 'question', 33, 'CI,性能,测试', '并行测试为什么偶尔读到另一个任务的数据', '单独执行总通过，同时运行两组测试后偶发唯一键冲突。连接字符串不同，但都指向同一个库，应该检查哪些隔离设置？'),
  ('eng1', '工程实践', 'pine', 'article', 18, 'Git,测试,评审', '一次评审只讨论一件事', '原来的补丁同时改排版、移动文件和修业务逻辑。审查者很难判断行为变化发生在哪里。

我先单独提交文件移动，再贴出失败用例和修复。评审时可以跳过纯排版提交，集中看输入、输出和错误分支。'),
  ('eng2', '工程实践', 'rain', 'article', 36, 'Playwright,测试,CI', '用两个浏览器上下文验证私稿隔离', '在同一窗口开两个页面会共享登录状态。现在作者和读者各用独立的浏览器上下文。

```python
author = browser.new_context()
reader = browser.new_context()
```

先验证读者搜索不到私稿，再让作者发布，最后比较读者找到的编号是否和原稿相同。'),
  ('eng3', '工程实践', 'stone', 'article', 56, '性能,监控,测试', '性能对照前先写清楚测量窗口', '旧报告把预热期算进了吞吐，延迟统计却只取稳定期。为了让两次结果可以比较，我保存了每个请求的起止时间和状态码。

复算时先固定窗口，再分别列出完成数、失败数和延迟分位数。超时请求保留在原始记录里。'),
  ('eng4', '工程实践', 'author', 'discussion', 20, 'Markdown,评审', '复盘里的代码片段留多少上下文合适', '同学拿到我截取的两行代码后，没法判断连接是在哪里创建的。贴完整文件又淹没了真正的修改。大家会如何取舍？'),
  ('eng5', '工程实践', 'iris', 'discussion', 45, 'Git,CI,测试', '你会如何处理只在流水线失败的用例', '本地跑了十遍都通过，流水线偶尔找不到文件。怀疑是路径大小写和工作目录不同。除了重跑，有哪些信息值得先留下？'),
  ('eng6', '工程实践', 'moss', 'question', 28, 'Markdown,Playwright,测试', '怎样检查代码块复制后仍然保留缩进', '编辑器预览里代码看起来正常，粘到终端后发现每行前面的空格变少了。想把这个问题写成浏览器回归用例。');

INSERT INTO posts(author_id,board_id,kind,title,body_markdown,publication_state,created_at,published_at,updated_at)
SELECT m.id,b.id,d.kind,d.title,d.body,'public',t - interval '2 hours',t,t
FROM demo_posts d JOIN members m USING(login) JOIN boards b ON b.name=d.board
-- 按固定条目标识错开一天内的发布时间，重复初始化仍保持相同顺序。
CROSS JOIN LATERAL (SELECT now()-make_interval(days=>d.age_days, mins=>mod(hashtext(d.slug),480)) AS t) stamp
ORDER BY d.age_days DESC,d.slug;

UPDATE demo_posts d SET post_id=p.id FROM posts p WHERE p.title=d.title;
INSERT INTO tags(name)
SELECT DISTINCT unnest(string_to_array(tags,',')) AS name FROM demo_posts ORDER BY name;
INSERT INTO post_tags
SELECT d.post_id,t.id FROM demo_posts d JOIN tags t ON t.name=ANY(string_to_array(d.tags,','));

-- 粗稿、缺板块、完整待发布、外链草稿、另一位成员的私稿。
INSERT INTO posts(author_id,board_id,kind,title,body_markdown,created_at,updated_at)
SELECT m.id,b.id,d.kind,d.title,d.body,now()-interval '1 day',now()-make_interval(mins=>d.age)
FROM (VALUES
  ('author',NULL,'article','雾松游标：给分页补一条回归用例',
   '同一时刻插入多条记录，逐页核对是否重复。

```python
for page in pages:
    for row in page:
        assert row.id not in seen
        seen.add(row.id)
```',5),
  ('author','工程实践','discussion','读书会下次选哪一章？',NULL,40),
  ('author','后端工程','article','用请求编号定位超时','从代理日志抄下请求编号，按相同编号查应用日志，再比较连接等待和实际执行耗时。',80),
  ('author','数据库','external','PostgreSQL 的事务隔离级别',NULL,150),
  ('reader','前端开发','question','星舟表单：切换页面后如何恢复输入','切换筛选条件时想保留尚未提交的表单。',30)
) d(login,board,kind,title,body,age)
JOIN members m USING(login) LEFT JOIN boards b ON b.name=d.board ORDER BY d.age;
INSERT INTO post_tags
SELECT p.id,t.id FROM posts p CROSS JOIN tags t WHERE p.title LIKE '雾松游标%' AND t.name='PostgreSQL';
INSERT INTO external_drafts
SELECT id,'https://www.postgresql.org/docs/current/transaction-iso.html','PostgreSQL 文档','按隔离级别对照两条事务的可见性。'
FROM posts WHERE kind='external' AND publication_state='draft';

-- 读者的关注流中有作者和标签两类来源。
INSERT INTO follow_authors SELECT r.id,a.id FROM members r,members a WHERE r.login='reader' AND a.login='author';
INSERT INTO follow_tags SELECT r.id,t.id FROM members r,tags t WHERE r.login='reader' AND t.name='索引';
