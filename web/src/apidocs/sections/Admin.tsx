import { Callout, CodeBlock, DocSection, Endpoint, FieldTable } from "../components";

export function AdminSections() {
  return (
    <>
      <DocSection
        id="admin-auth"
        title="管理端 · 登录与会话"
        lead="管理端是独立入口 /admin，监控端不提供任何链接。除登录外，所有接口需要 Cookie；写操作还需要 CSRF 请求头。"
      >
        <Endpoint method="POST" path="/api/admin/login" auth="无" summary="管理员登录，成功后下发 HttpOnly 会话 Cookie。">
          <FieldTable
            rows={[
              { name: "password", type: "string", req: "必填", desc: "管理员密码。失败按 IP 限制 5 分钟 10 次。" }
            ]}
          />
          <FieldTable
            dense
            rows={[
              { name: "ok", type: "boolean", req: "—", desc: "恒为 true。" },
              { name: "username", type: "string", req: "—", desc: "固定为 admin。" },
              { name: "must_change_password", type: "boolean", req: "—", desc: "是否仍在使用初始密码。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="GET" path="/api/admin/session" auth="无（可选 Cookie）" summary="查询当前会话；未登录也返回 200。">
          <FieldTable
            dense
            rows={[
              { name: "authenticated", type: "boolean", req: "—", desc: "是否已登录。" },
              { name: "username", type: "string | null", req: "—", desc: "登录用户名；未登录为 null。" },
              { name: "site_name", type: "string", req: "—", desc: "站点名称。" },
              { name: "must_change_password", type: "boolean", req: "—", desc: "是否仍在使用初始密码。" },
              { name: "version", type: "string", req: "—", desc: "服务版本。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="POST" path="/api/admin/password" auth="Cookie + CSRF" summary="修改管理员密码。成功后会删除初始密码文件。">
          <FieldTable
            rows={[
              { name: "current", type: "string", req: "必填", desc: "当前密码。" },
              { name: "next", type: "string", req: "必填", desc: "新密码，至少 8 位。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="POST" path="/api/admin/logout" auth="无" summary="清除会话 Cookie。">
          <FieldTable dense rows={[{ name: "ok", type: "boolean", req: "—", desc: "恒为 true。" }]} />
        </Endpoint>

        <CodeBlock
          lang="bash"
          title="带 CSRF 头的写请求"
          code={`curl -b cookies.txt -X PATCH http://192.168.1.10:8848/api/admin/hosts/<id> \\
  -H "Content-Type: application/json" \\
  -H "X-Requested-With: hwm" \\
  -d '{"group":"算法组","tags":["4090","训练"]}'`}
        />
      </DocSection>

      <DocSection
        id="admin-hosts"
        title="管理端 · 主机台账"
        lead="查看全部主机（含 pending / disabled），编辑台账字段，审批、禁用、重置令牌与删除。"
      >
        <Endpoint method="GET" path="/api/admin/hosts" auth="Cookie" summary="返回全部主机，含管理字段。">
          <FieldTable
            rows={[
              { name: "status", type: "string", req: "可选", desc: "all（默认）| pending | approved | disabled。" }
            ]}
          />
          <FieldTable
            dense
            rows={[
              { name: "hosts", type: "array<AdminHost>", req: "—", desc: "HostSummary 的全部字段，另含管理字段，见下表。" },
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" }
            ]}
          />
          <div className="doc-h3">AdminHost 扩展字段</div>
          <FieldTable
            dense
            rows={[
              { name: "token_prefix", type: "string", req: "—", desc: "Agent Token 前 10 位，用于核对。" },
              { name: "created_at", type: "integer", req: "—", desc: "登记时间。" },
              { name: "approved_at", type: "integer | null", req: "—", desc: "首次审批时间。" },
              { name: "note", type: "string", req: "—", desc: "管理员备注。" },
              { name: "address", type: "string", req: "—", desc: "IP 地址（与 host.ip 相同）。" },
              { name: "arch", type: "string", req: "—", desc: "系统架构。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="PATCH" path="/api/admin/hosts/{id}" auth="Cookie + CSRF" summary="更新台账字段。所有字段可选，只传需要修改的字段。">
          <FieldTable
            rows={[
              { name: "display_name", type: "string", req: "可选", desc: "显示名，最长 64 字符。" },
              { name: "group", type: "string", req: "可选", desc: "分组，最长 40 字符。" },
              { name: "owner", type: "string", req: "可选", desc: "负责人，最长 40 字符。" },
              { name: "note", type: "string", req: "可选", desc: "备注，最长 200 字符。" },
              { name: "tags", type: "array<string>", req: "可选", desc: "标签，最多 12 个，每个最长 24 字符。" },
              { name: "status", type: "string", req: "可选", desc: "pending | approved | disabled；一般使用专用动作接口。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="POST" path="/api/admin/hosts/{id}/approve" auth="Cookie + CSRF" summary="审批通过待审批主机。" />
        <Endpoint method="POST" path="/api/admin/hosts/{id}/disable" auth="Cookie + CSRF" summary="禁用主机，停止入库与展示。" />
        <Endpoint method="POST" path="/api/admin/hosts/{id}/enable" auth="Cookie + CSRF" summary="重新启用主机。" />
        <Endpoint method="POST" path="/api/admin/hosts/{id}/reset-token" auth="Cookie + CSRF" summary="重置 Agent Token，主机转为待审批，允许重新登记。">
          <FieldTable
            dense
            rows={[
              { name: "ok", type: "boolean", req: "—", desc: "恒为 true。" },
              { name: "agent_token", type: "string", req: "—", desc: "新的 64 位令牌，仅本次返回。" },
              { name: "message", type: "string", req: "—", desc: "中文说明。" }
            ]}
          />
          <Callout tone="warn" title="重置后的流程">
            主机状态回到 pending，旧令牌立即失效；被控端重新登记（同一 hostname）会覆盖令牌，管理员再次审批后恢复入监控。
          </Callout>
        </Endpoint>

        <Endpoint method="DELETE" path="/api/admin/hosts/{id}" auth="Cookie + CSRF" summary="删除主机及其样本、快照与进程历史，不可恢复。" />
      </DocSection>

      <DocSection
        id="admin-settings"
        title="管理端 · 系统设置"
        lead="读取或部分更新全局设置。PUT 只提交需要修改的字段，服务端会做范围裁剪与类型校验。"
      >
        <Endpoint method="GET" path="/api/admin/settings" auth="Cookie" summary="返回全部设置。" />
        <Endpoint method="PUT" path="/api/admin/settings" auth="Cookie + CSRF" summary="部分更新设置，返回更新后的完整对象。">
          <FieldTable
            rows={[
              { name: "site_name", type: "string", req: "可选", desc: "站点名称，最长 80 字符，默认「音乐制作部 · 算力资源监控」。" },
              { name: "report_interval_sec", type: "integer", req: "可选", desc: "上报间隔，1–120 秒，默认 5。" },
              { name: "offline_after_sec", type: "integer", req: "可选", desc: "离线判定，10–3600 秒，默认 30。" },
              { name: "sample_interval_sec", type: "integer", req: "可选", desc: "样本落库间隔，5–600 秒，默认 15。" },
              { name: "retention_days", type: "integer", req: "可选", desc: "样本保留天数，1–365，默认 14。" },
              { name: "auto_approve", type: "boolean", req: "可选", desc: "新主机自动审批，默认 true。" },
              { name: "require_enrollment_key", type: "boolean", req: "可选", desc: "注册是否要求注册码，默认 false。" },
              { name: "enrollment_key", type: "string", req: "可选", desc: "注册码，最长 64 字符；开启要求时不能为空。" },
              { name: "cpu_busy_threshold", type: "integer", req: "可选", desc: "CPU 繁忙阈值，1–100，默认 70。" },
              { name: "gpu_busy_threshold", type: "integer", req: "可选", desc: "GPU 繁忙阈值，1–100，默认 60。" },
              { name: "mem_busy_threshold", type: "integer", req: "可选", desc: "内存繁忙阈值，1–100，默认 85。" },
              { name: "idle_window_min", type: "integer", req: "可选", desc: "空闲窗口，1–1440 分钟，默认 30；连续该时长未达到繁忙阈值才视为空闲。" },
              { name: "agent_api_enabled", type: "boolean", req: "可选", desc: "是否开放 /api/v1，默认 true。" },
              { name: "default_range", type: "string", req: "可选", desc: "默认时序范围：1h | 6h | 24h | 7d。" },
              { name: "spark_points", type: "integer", req: "可选", desc: "迷你趋势点数，10–240，默认 60。" }
            ]}
          />
          <CodeBlock
            lang="bash"
            title="更新设置"
            code={`curl -b cookies.txt -X PUT http://192.168.1.10:8848/api/admin/settings \\
  -H "Content-Type: application/json" -H "X-Requested-With: hwm" \\
  -d '{"cpu_busy_threshold":75,"retention_days":30}'`}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="admin-keys"
        title="管理端 · API 密钥与审计"
        lead="创建、列出、吊销只读 API Key；密钥明文只在创建时返回一次。"
      >
        <Endpoint method="GET" path="/api/admin/api-keys" auth="Cookie" summary="列出密钥（不返回明文）。">
          <FieldTable
            dense
            rows={[
              { name: "id", type: "string", req: "—", desc: "密钥 ID。" },
              { name: "name", type: "string", req: "—", desc: "名称。" },
              { name: "prefix", type: "string", req: "—", desc: "前 12 位，例如 hwm_8bcf3bcf。" },
              { name: "created_at", type: "integer", req: "—", desc: "创建时间。" },
              { name: "last_used_at", type: "integer | null", req: "—", desc: "最后使用时间；从未使用为 null。" },
              { name: "enabled", type: "boolean", req: "—", desc: "是否启用。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="POST" path="/api/admin/api-keys" auth="Cookie + CSRF" summary="创建密钥，返回一次性明文。">
          <FieldTable
            rows={[{ name: "name", type: "string", req: "必填", desc: "密钥名称，最长 40 字符。" }]}
          />
          <FieldTable
            dense
            rows={[
              { name: "id", type: "string", req: "—", desc: "密钥 ID。" },
              { name: "name", type: "string", req: "—", desc: "名称。" },
              { name: "key", type: "string", req: "—", desc: "44 位明文，仅本次返回。" },
              { name: "prefix", type: "string", req: "—", desc: "前 12 位。" }
            ]}
          />
          <CodeBlock
            lang="json"
            title="响应"
            code={`{ "id": "a1b2c3d4e5f6a7b8", "name": "调度器", "key": "hwm_...44 位...", "prefix": "hwm_8bcf3bcf" }`}
          />
          <Callout tone="warn" title="只显示一次">
            服务端只保存 SHA-256 哈希。关闭弹窗后无法再次查看明文，只能吊销后重新创建。
          </Callout>
        </Endpoint>

        <Endpoint method="DELETE" path="/api/admin/api-keys/{id}" auth="Cookie + CSRF" summary="吊销密钥，立即失效。" />
        <Endpoint method="GET" path="/api/admin/audit" auth="Cookie" summary="审计日志，按时间倒序，最多 500 条。">
          <FieldTable
            dense
            rows={[
              { name: "id", type: "integer", req: "—", desc: "自增 ID。" },
              { name: "ts", type: "integer", req: "—", desc: "时间。" },
              { name: "actor", type: "string", req: "—", desc: "操作者：admin / system / agent:<hostname> / anonymous。" },
              { name: "action", type: "string", req: "—", desc: "动作，例如 login、approve_host、update_settings、create_api_key。" },
              { name: "target", type: "string", req: "—", desc: "操作对象。" },
              { name: "detail", type: "string", req: "—", desc: "变更详情。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="GET" path="/api/admin/stats" auth="Cookie" summary="服务状态：数据库大小、样本数、运行时长与版本。">
          <FieldTable
            dense
            rows={[
              { name: "db_size", type: "integer", req: "—", desc: "SQLite 文件大小，字节。" },
              { name: "samples", type: "integer", req: "—", desc: "样本行数。" },
              { name: "hosts", type: "integer", req: "—", desc: "主机总数（含 pending/disabled）。" },
              { name: "events", type: "integer", req: "—", desc: "事件总数。" },
              { name: "version", type: "string", req: "—", desc: "服务版本。" },
              { name: "build", type: "string", req: "—", desc: "构建标记，用于确认是否已升级到最新版。" },
              { name: "uptime", type: "integer", req: "—", desc: "服务运行时长，秒。" },
              { name: "server_time", type: "integer", req: "—", desc: "服务端时间。" },
              { name: "port", type: "integer", req: "—", desc: "监听端口。" }
            ]}
          />
        </Endpoint>
      </DocSection>
    </>
  );
}
