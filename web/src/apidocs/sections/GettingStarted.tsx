import { Callout, CodeBlock, DocSection, Endpoint, FieldTable, InlineCode, Pill } from "../components";

export function GettingStartedSections() {
  return (
    <>
      <DocSection
        id="overview"
        title="概览"
        lead="Host Monitor 通过被控端 Agent 主动上报数据，服务端统一入库并通过 REST / WebSocket 对外提供读取能力。本文档覆盖全部公开接口、字段类型、认证方式、错误码与调用示例。"
      >
        <div className="doc-inline-grid">
          <div className="doc-stat">
            <span>REST Base URL</span>
            <b>http://&lt;服务器IP&gt;:8848</b>
          </div>
          <div className="doc-stat">
            <span>实时通道</span>
            <b>ws://&lt;服务器IP&gt;:8848/ws/live</b>
          </div>
          <div className="doc-stat">
            <span>数据格式</span>
            <b>application/json; charset=utf-8</b>
          </div>
          <div className="doc-stat">
            <span>接口版本</span>
            <b>v1.0.0 · Agent API /api/v1</b>
          </div>
        </div>

        <div className="doc-h3">角色与数据流</div>
        <ul>
          <li><b>被控端 Agent</b>：每 5 秒调用 <InlineCode>POST /api/agent/report</InlineCode> 上报 CPU、GPU、内存、磁盘、网络与进程快照。</li>
          <li><b>监控 Web</b>：通过 <InlineCode>/api/overview</InlineCode> 首屏加载，随后使用 <InlineCode>/ws/live</InlineCode> 接收每 3 秒一次的推送。</li>
          <li><b>管理 Web</b>：独立入口 <InlineCode>/admin</InlineCode>，使用 HttpOnly 会话 Cookie 调用 <InlineCode>/api/admin/*</InlineCode>。</li>
          <li><b>脚本 / AI Agent</b>：使用只读 API Key 调用 <InlineCode>/api/v1/*</InlineCode>，或通过 CLI / MCP 工具访问。</li>
        </ul>

        <div className="doc-h3">接口分组</div>
        <FieldTable
          rows={[
            { name: "/api/agent/*", type: "Agent 写入", req: "—", desc: "注册、上报、配置下发、注销。需要被控端令牌。" },
            { name: "/api/*", type: "Web 只读", req: "—", desc: "总览、主机、时序、进程、内存构成、事件。默认无认证，仅限可信局域网。" },
            { name: "/api/v1/*", type: "Agent 只读", req: "—", desc: "面向脚本与 AI 的稳定接口，需要 X-Api-Key。" },
            { name: "/api/admin/*", type: "管理端", req: "—", desc: "审批、台账、设置、密钥、审计。需要管理员会话。" },
            { name: "/ws/live", type: "WebSocket", req: "—", desc: "实时快照推送，无认证，仅限可信局域网。" },
            { name: "/healthz", type: "健康检查", req: "—", desc: "返回服务版本、时间与运行时长，无需认证。" }
          ]}
        />

        <Callout tone="warn" title="部署边界">
          平台按「可信局域网」设计，默认 HTTP、无 TLS。若需跨网访问，请前置 Nginx/Caddy 终止 TLS、限制来源，
          并不要将 8848 端口直接暴露到公网。
        </Callout>
      </DocSection>

      <DocSection
        id="conventions"
        title="通用约定"
        lead="所有接口遵循同一套时间、单位、类型与空值约定。字段类型使用 JSON Schema 风格描述，例如 string、integer、number、boolean、object、array&lt;T&gt;、T | null。"
      >
        <FieldTable
          rows={[
            { name: "时间戳", type: "integer", req: "—", desc: "Unix epoch 秒（10 位）。前端按浏览器时区格式化，服务端不做时区转换。" },
            { name: "容量", type: "integer", req: "—", desc: "字节（Byte），1 KB = 1024 B，1 GB = 1024³ B。" },
            { name: "速率", type: "number", req: "—", desc: "字节/秒（B/s），保留 1 位小数。网络与磁盘吞吐均为瞬时速率。" },
            { name: "百分比", type: "number", req: "—", desc: "0–100 的浮点数。进程 CPU 可超过 100（多核累计），主机 CPU 不超过 100。" },
            { name: "温度", type: "number | null", req: "—", desc: "摄氏度（℃），保留 1 位小数；无法读取时为 null。" },
            { name: "功耗", type: "number | null", req: "—", desc: "瓦特（W）；NVML 不支持时返回 null。" },
            { name: "频率", type: "integer | null", req: "—", desc: "MHz。" },
            { name: "主机 ID", type: "string", req: "—", desc: "32 位十六进制字符串（UUID4 hex），注册时由服务端生成。" },
            { name: "Agent Token", type: "string", req: "—", desc: "64 位十六进制字符串，仅注册/重置时返回一次，服务端只存 SHA-256。" },
            { name: "API Key", type: "string", req: "—", desc: "44 位，固定前缀 hwm_ + 40 位十六进制；创建时仅返回一次明文。" },
            { name: "空值", type: "null", req: "—", desc: "无法采集或不适用的字段统一返回 null，不返回 0 或空字符串来混淆语义。" },
            { name: "路径参数", type: "string", req: "—", desc: "主机 ID 直接放入路径，例如 /api/hosts/9f1c...；需 URL 编码。" },
            { name: "查询参数", type: "string", req: "—", desc: "可选参数可省略；布尔值使用 true / false；枚举值区分大小写。" },
            { name: "进程数量", type: "integer", req: "—", desc: "每次上报最多 40 条进程，服务端只保留最近一次快照。" }
          ]}
        />

        <div className="doc-h3">枚举值</div>
        <FieldTable
          rows={[
            { name: "status", type: "enum", req: "—", desc: "pending（待审批）| approved（已审批）| disabled（已禁用）" },
            { name: "state", type: "enum", req: "—", desc: "online（30 秒内有心跳）| offline（超时或未启用）" },
            { name: "range", type: "enum", req: "—", desc: "1h | 6h | 24h | 7d；分别对应步长 15s / 60s / 300s / 1800s（整队时序 1h 为 30s）" },
            { name: "metric", type: "enum", req: "—", desc: "cpu | gpu | mem | net，用于 /api/fleet/series" },
            { name: "event.level", type: "enum", req: "—", desc: "info | warn | crit" },
            { name: "sort", type: "enum", req: "—", desc: "cpu | mem（进程）；name | cpu | gpu | mem（主机列表）" },
            { name: "GPU vendor", type: "string", req: "—", desc: "nvidia | amd | intel；非 NVIDIA 显卡可能没有利用率数据。" }
          ]}
        />

        <Callout tone="info" title="统计口径">
          <b>gpu_total / gpu_idle / 空闲 GPU 候选</b> 只统计能上报 <InlineCode>util</InlineCode> 的显卡（通常为 NVIDIA 独显）。
          Intel/AMD 集显与未知驱动的显卡会被跳过，避免被误判为 0% 空闲；集显仍会出现在单机详情的硬件配置中。
        </Callout>
      </DocSection>

      <DocSection
        id="auth"
        title="认证与权限"
        lead="接口分四类身份。被控端写接口使用每台主机的 Agent Token；脚本与 AI 使用只读 API Key；管理端使用会话 Cookie；监控 Web 默认匿名只读。"
      >
        <FieldTable
          rows={[
            { name: "X-Agent-Token", type: "string", req: "必填", desc: "被控端注册后获得；用于 /api/agent/report、/api/agent/config、/api/agent/unregister。" },
            { name: "X-Api-Key", type: "string", req: "必填", desc: "只读 API 密钥，管理端「API 密钥」创建；用于全部 /api/v1/* 接口。" },
            { name: "Authorization", type: "string", req: "可选", desc: "支持 Bearer <API Key> 形式，等价于 X-Api-Key。" },
            { name: "hwm_session", type: "string", req: "必填", desc: "管理端 HttpOnly Cookie，登录成功后由服务端 Set-Cookie，有效期 12 小时。" },
            { name: "X-Requested-With", type: "string", req: "必填", desc: "管理端所有非 GET 请求必须为 hwm，用于 CSRF 防护。" }
          ]}
        />

        <div className="doc-h3">只读 API Key</div>
        <CodeBlock
          lang="bash"
          title="请求头"
          code={`# 方式一
curl -H "X-Api-Key: hwm_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" \\
  "http://192.168.1.10:8848/api/v1/fleet/idle"

# 方式二
curl -H "Authorization: Bearer hwm_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" \\
  "http://192.168.1.10:8848/api/v1/fleet/overview"`}
        />
        <p>
          密钥在管理端 <InlineCode>/admin/api-keys</InlineCode> 创建与吊销；服务端只保存 SHA-256，明文仅创建时展示一次。
          管理端关闭「Agent API」后，所有 <InlineCode>/api/v1/*</InlineCode> 请求返回 403。
        </p>

        <div className="doc-h3">被控端 Token</div>
        <p>
          注册响应中的 <InlineCode>agent_token</InlineCode> 仅返回一次。每台主机独立令牌，服务端只存哈希；
          管理员重置令牌后主机转为待审批，需要用同一 hostname 重新登记。
        </p>

        <div className="doc-h3">管理端会话</div>
        <p>
          <InlineCode>POST /api/admin/login</InlineCode> 成功后下发 <InlineCode>hwm_session</InlineCode>（HttpOnly、SameSite=Lax、Path=/）。
          修改类请求（POST/PATCH/PUT/DELETE）必须额外携带 <InlineCode>X-Requested-With: hwm</InlineCode>。
          登录失败按来源 IP 限制为 5 分钟 10 次。
        </p>
        <CodeBlock
          lang="bash"
          title="管理端登录"
          code={`curl -c cookies.txt -X POST http://192.168.1.10:8848/api/admin/login \\
  -H "Content-Type: application/json" \\
  -d '{"password":"your-password"}'

curl -b cookies.txt http://192.168.1.10:8848/api/admin/settings`}
        />
      </DocSection>

      <DocSection
        id="errors"
        title="错误与状态码"
        lead="所有错误响应使用统一结构，HTTP 状态码表达类别，error.code 表达具体原因，error.message 为可直接展示的中文说明。"
      >
        <CodeBlock
          lang="json"
          title="错误响应"
          code={`{
  "error": {
    "code": "duplicate_host",
    "message": "该主机已登记为「RENDER-01」。如为换机或重装，请管理员在管理端重置令牌后再登记。"
  }
}`}
        />

        <FieldTable
          rows={[
            { name: "error.code", type: "string", req: "—", desc: "稳定的机器可读错误码，见下表。" },
            { name: "error.message", type: "string", req: "—", desc: "中文错误说明，可直接展示；不要依赖其精确文案做逻辑判断。" }
          ]}
        />

        <div className="doc-h3">HTTP 状态码</div>
        <FieldTable
          rows={[
            { name: "200", type: "成功", req: "—", desc: "读取或更新成功。" },
            { name: "201", type: "已创建", req: "—", desc: "被控端注册成功、创建 API Key 成功。" },
            { name: "400", type: "参数错误", req: "—", desc: "JSON 结构、类型或必填字段不合法。" },
            { name: "401", type: "未认证", req: "—", desc: "缺少或无效的 Agent Token / API Key / 管理会话。" },
            { name: "403", type: "无权限", req: "—", desc: "注册码错误、主机被禁用、Agent API 已关闭、缺少 CSRF 头。" },
            { name: "404", type: "不存在", req: "—", desc: "主机 ID、API Key、页面不存在。" },
            { name: "409", type: "冲突", req: "—", desc: "主机已登记（duplicate_host）。" },
            { name: "429", type: "限流", req: "—", desc: "管理端登录尝试过于频繁。" },
            { name: "500", type: "服务端错误", req: "—", desc: "未预期异常；服务端日志会记录堆栈。" }
          ]}
        />

        <div className="doc-h3">错误码</div>
        <FieldTable
          rows={[
            { name: "validation_error", type: "400", req: "—", desc: "请求参数校验失败。" },
            { name: "invalid_host", type: "400", req: "—", desc: "注册缺少 hostname。" },
            { name: "bad_enrollment_key", type: "403", req: "—", desc: "注册码不正确或未提供。" },
            { name: "duplicate_host", type: "409", req: "—", desc: "hostname 已存在于已审批/已禁用主机。" },
            { name: "missing_token", type: "401", req: "—", desc: "缺少 X-Agent-Token。" },
            { name: "invalid_token", type: "401", req: "—", desc: "Agent Token 无效或已重置。" },
            { name: "agent_mismatch", type: "403", req: "—", desc: "令牌与请求体 agent_id 不匹配。" },
            { name: "unauthorized", type: "401", req: "—", desc: "管理端会话不存在或已过期。" },
            { name: "csrf", type: "403", req: "—", desc: "管理端写请求缺少 X-Requested-With: hwm。" },
            { name: "missing_api_key", type: "401", req: "—", desc: "缺少 X-Api-Key。" },
            { name: "invalid_api_key", type: "401", req: "—", desc: "API Key 无效或已吊销。" },
            { name: "api_disabled", type: "403", req: "—", desc: "管理端关闭了 Agent API。" },
            { name: "rate_limited", type: "429", req: "—", desc: "登录尝试过于频繁。" },
            { name: "bad_password", type: "401/400", req: "—", desc: "登录密码错误 / 修改密码时当前密码错误。" },
            { name: "weak_password", type: "400", req: "—", desc: "新密码少于 8 位。" },
            { name: "not_found", type: "404", req: "—", desc: "目标主机、密钥或接口不存在。" }
          ]}
        />

        <p>
          被控端建议：网络错误按 5→60 秒指数退避重试；收到 401 时标记登记失效并提示用户重新登记；
          收到 403 时记录日志并停止重试，直到管理员处理。
        </p>
      </DocSection>
    </>
  );
}
