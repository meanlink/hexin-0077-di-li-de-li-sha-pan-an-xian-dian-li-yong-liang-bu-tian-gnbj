# 堤粒 · 地理沙盘岸线垫粒用量与补填

梅浦少年地理教室的四名值班员在沙盘复原岸段时需留每档粒料作对照。过去凭估计发料易领走对照份，发出去的整袋也常被当作全部消耗，补填前后没有统一读数。本 API 按三点深度和断面宽预估正值用量，发料时锁定分档库存，补填后按退料核算净耗并保存三点实测。场景用于地理教具的合成数据。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18506/health
curl -fsS http://127.0.0.1:18506/openapi.json
```

本机网关、后端与 PostgreSQL 使用 18506、19506、18006。Worker 后台拟合，Redis 保存心跳。环境文件设置端口、口令、JWT 和 seed。后端领域代码在 backend/domain，约束在 backend/migrations。宿主可配置 DATABASE_URL、REDIS_URL、JWT_SECRET、PROJECT_ID 后启动 uvicorn main:app 和 python -m core.queue_worker。重复 seed 保留库存余额与账。许可见 LICENSE。

| 账号 | 密码 | 职责 |
|---|---|---|
| admin | admin-hexin-demo | 审查发料和完成后独立见证 |
| operator | operator-hexin-demo | 记录岸槽、发拟合、补填后退料 |
| viewer | viewer-hexin-demo | 看预测、存量和用料台账 |

POST /auth/login 返回 Bearer 凭证。角色见 core/access.py 和迁移 001，粒档在 domain/training.py 和迁移 010/020，运动与完成状态见 domain/movements.py、finishes.py 和迁移 030。

## 教具补填剧本

1. 13:00 GET /banks/BANK-M07 查看断面宽 230 mm，GET /stores/STORE-FINE 细粒 1,000 g，其中留 220 g 对照。
2. 13:10 向 POST /rounds 提交 ref、bank_code、store_code、before_left_mm、before_center_mm、before_right_mm。三点为 6、8、7 mm。
3. 13:15 POST /rounds/{ref}/estimate，查询 GET /jobs/{id}，获得本次细档用量与三个粒档对照估计。
4. 13:20 管理员用 POST /rounds/{ref}/issue 提交 quantity_g。超过 780 g 会伤及对照余量。合规发料时扣库并写出账。
5. 13:40 POST /rounds/{ref}/finish 提交 after_left_mm、after_center_mm、after_right_mm、returned_g。补填后为 1.1、1.4、1.2 mm，退回 45 g，料账按实扣除净施工量。
6. 13:50 管理员 POST /rounds/{ref}/witness。GET /rounds/{ref} 可核对填前、填后、发放与退回，未达平整门槛的轮次不能见证。

## 整班估量与袋签

备课时值班员把同班二十桌的补填单放在一起估量，按班出百克整袋的袋签。每桌用量按槽体几何估算（断面宽 × 三点平均槽深 × 标准槽长 1200 mm × 粒档容重），全班按整班口径分袋：每桌先取估算袋数的整数部分，余袋按 先开课桌 → 离柜远桌 → 估算尾数大 的顺序逐桌补一袋，两拨优先桌登记时不许重合。这样每桌袋重与该桌试铺用量差不到一袋，全班袋重与全班试铺总重相差不超过 4%；若逐桌向上取整，宽 100 mm、深 3.5 mm 的细粒小浅槽一班二十桌会多备一成多。试铺秤数在袋签贴齐前保持密封，揭晓后才能对账。

袋签逐桌提交落库：贴签到一半中断，已贴的桌仍认原袋数；同班重试不重复出签；GET /classes/{code}/reconcile 按桌点袋、按班合计，并重算分袋计划与已贴袋签逐桌核对。连续十二个班的"发起整班估量到查齐袋签"耗时在 tests/test_class_api.py 的性能用例中校验，p95 不超过 500 ms。

| 端点 | 角色 | 说明 |
|---|---|---|
| POST /classes | operator | 开班（code、desk_count） |
| POST /classes/{code}/slips | operator | 登记一桌补填单：岸段、粒档、三点槽深、先开课/离柜远标记 |
| GET /classes/{code}/slips | 任意 | 查看全班补填单 |
| POST /classes/{code}/bag-labels | operator | 发起整班估量并出齐袋签（幂等） |
| GET /classes/{code}/bag-labels | 任意 | 按班查齐每张补填单的袋签，含多领原因 |
| POST /classes/{code}/weighings | operator | 袋签贴齐后揭晓一桌试铺秤数 |
| GET /classes/{code}/reconcile | 任意 | 按桌按班对账与袋签审计 |

### 整班剧本

1. 备课 POST /classes 开 CLS-13（二十桌），逐桌 POST /classes/CLS-13/slips 登记岸段 BANK-S10、细粒 STORE-FINE、三点槽深 3.4/3.5/3.6 mm；1–3 号桌先开课，18–20 号桌离料柜远。
2. POST /classes/CLS-13/bag-labels 发起整班估量：每桌约 630 g，全班出 126 袋而不是逐桌取整的 140 袋。袋签上 extra_bag 与 reason 标明哪桌多领一袋、为什么（先开课、离柜远或尾数最大）。
3. GET /classes/CLS-13/bag-labels 按班查齐二十张袋签；重复第 2 步不会重复出签。
4. 试铺结束后逐桌 POST /classes/CLS-13/weighings 揭晓秤数；袋签未贴齐时此接口拒绝开秤。
5. GET /classes/CLS-13/reconcile 核对：每桌袋重与秤数差不到 100 g，全班袋重与全班秤数差不超过 4%，袋签与重算计划逐桌相符。

## 模型

使用带对数链接的 Gamma 广义线性回归，以缩放的断面宽度、平均槽深和两列粒档指示变量训练 75 条合成正值样本，正则系数 0.01。输出向上取整为克数，保留三个粒档的预测与输入训练摘要。发料、退库和对照余量以台账与实物批次分别约束。整班分袋不走 GLM：桌面槽体规整，按槽体容积乘粒档容重（细 1.50、中 1.55、粗 1.65 g/cm³）估每桌克数，再以最大余数法把全班袋数取整到总估算的四舍五入，余袋按上述优先级落桌。
