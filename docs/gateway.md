# 把 Jarvis 安全地开放出去（防火墙网关方案）

Jarvis 现在监听：
- `0.0.0.0:8765` WebSocket —— 语音通道，也能发文字命令（= 全部工具能力）
- `0.0.0.0:8766` HTTP —— HUD 页面 + `/upload`
- 令牌在 `~/.jarvis/lan_token.txt`，认证走 `?token=` / cookie / `X-Jarvis-Token` 头

**不要把 8765/8766 直接映射到公网。**

## 三条路线

### A. 只给自己用：Tailscale / WireGuard（最推荐，零公网暴露）
- 装 Tailscale（或 WireGuard），两端加入同一个私网
- 只访问 tailnet 内地址；公网扫描器看不到端口
- 不需要证书、WAF、登录页

### B. 要公网但不想开端口：Cloudflare Tunnel + Cloudflare Access
```yaml
# ~/.cloudflared/config.yml
tunnel: jarvis
credentials-file: C:\Users\xiao\.cloudflared\<id>.json
ingress:
  - hostname: jarvis.example.com
    service: http://127.0.0.1:8766       # HUD
  - hostname: jarvis-api.example.com
    service: http://127.0.0.1:8765       # WebSocket（cloudflared 支持 Upgrade）
  - service: http_status:404
```
- `cloudflared tunnel run jarvis`
- Cloudflare 后台 → Zero Trust → Access → 给两个 hostname 加策略（只需本人邮箱 OTP 或 GitHub 登录）
- TLS 自动，Cloudflare 自带基础 WAF 与限速

### C. 自建网关：Caddy/Nginx + Authelia/Authentik + WAF
```caddyfile
jarvis.example.com {
    encode gzip
    @ws {
        header Connection *Upgrade*
        header Upgrade    websocket
    }
    reverse_proxy @ws 127.0.0.1:8765
    reverse_proxy 127.0.0.1:8766

    forward_auth http://127.0.0.1:9091 {
        uri /api/verify?rd=https://auth.example.com/
        copy_headers Remote-User Remote-Email
    }

    request_body {
        max_size 200MB            # 与 JARVIS_UPLOAD_MAX_MB 对齐
    }
    rate_limit {
        zone jarvis {
            key {remote_host}
            events 20
            window 1m
        }
    }
    header {
        Strict-Transport-Security "max-age=31536000"
        X-Content-Type-Options nosniff
        X-Frame-Options DENY
    }
}
```
- 认证：Authelia（轻）或 Authentik（功能全），提供 TOTP / WebAuthn
- WAF：SafeLine 雷池（docker 一键），或 Coraza / ModSecurity + OWASP CRS
- 封禁：CrowdSec（`cs-firewall-bouncer`）
- Jarvis 侧：`JARVIS_HOST=127.0.0.1`（默认就是），只让网关回源

## 开源件清单
| 层 | 项目 | 备注 |
|---|---|---|
|  Tunnel / Access | `cloudflared`、Cloudflare Access | 不开端口最常见的选择 |
| 私网 | Tailscale、WireGuard、ZeroTier | 最稳，公网不可见 |
| 反代 / TLS | Caddy、Nginx、Traefik | Caddy 自动证书 + WS 无痛 |
| 登录 / SSO | Authelia、Authentik | 前向认证，接 TOTP/WebAuthn |
| WAF | chaitin/SafeLine、corazawaf/coraza、ModSecurity + OWASP CRS、BunkerWeb | 雷池对中文场景适配好 |
| 防护联动 | CrowdSec | 自动封扫描/爆破源 |

## Jarvis 侧已经做的加固
- WS 与 HTTP 都做同源校验（`Origin` 必须和 `Host` 同 host；`null`/`file:` 放行，仅桌面窗口/CLI）
- 令牌支持 `X-Jarvis-Token` 请求头（不再只靠 URL query），`Origin` 不对直接拒
- `/upload` 限制 200 MB（环境变量 `JARVIS_UPLOAD_MAX_MB` 可调）
- 权限门控 `guard.py`：删除/移动前检查路径，敏感目录与系统目录拒绝

## 还需注意
- 令牌放 URL 会进浏览器历史/代理日志 → 建议只用 header 或首次登录后 cookie
- 若要公网，务必套 TLS；WebSocket 也要 `wss://`
- 给 Jarvis 的工具加限速/审计日志（还没做）
