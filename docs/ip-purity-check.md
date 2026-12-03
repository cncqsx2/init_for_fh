# IP 纯净度查询手册

用现成 HTTP 接口判断 IP 是否干净：是否机房/VPN/代理、是否上黑名单、信誉分多少。多数只需一行 `curl`。

## 1. 先拿到要查的 IP

查本机出口公网 IP：

```bash
curl -s ifconfig.me
curl -s icanhazip.com
curl -s checkip.me
curl -4 ifconfig.me
curl -6 ifconfig.me
```

`-4` / `-6` 分别强制 IPv4 / IPv6。

## 2. 免 Key 的一键查询

这些接口不需要注册，适合临时排查。

### 2.1 IP 健康度（推荐先看这个）

返回信誉分、住宅/机房、VPN、代理、Tor、滥用标记。

```bash
# 当前出口 IP，文本格式
curl -fsS 'https://ip.huzhihui.com/api/ip/health?format=text'

# 当前出口 IP，JSON
curl -fsS 'https://ip.huzhihui.com/api/ip/health'

# 指定 IP
curl -fsS 'https://ip.huzhihui.com/api/ip/health?ip=1.1.1.1'
curl -fsS 'https://ip.huzhihui.com/api/ip/health?ip=1.1.1.1&format=text'
```

分数大致含义：75–100 较干净，45–74 一般，低于 45 风险偏高。

### 2.2 归属 + VPN/代理/机房标记

```bash
# 当前出口
curl -s ipinfo.io
curl -s checkip.me/json

# 指定 IP
curl -s ipinfo.io/1.1.1.1
curl -s checkip.me/1.1.1.1

# 只要单个字段（纯文本）
curl -s checkip.me/1.1.1.1/isp
curl -s checkip.me/1.1.1.1/hosting
curl -s checkip.me/vpn
curl -s checkip.me/country
```

`org` / `isp` 里出现 AWS、GCP、DigitalOcean、Linode、阿里云、腾讯云等，基本是机房 IP。`hosting=true` 同理。

### 2.3 DNS 黑名单（DNSBL）汇总

一次查 Spamhaus、Barracuda、SpamCop 等多家列表：

```bash
curl -s 'https://hackmyip.com/api/blacklist?ip=1.1.1.1'
```

关注 `clean`、`listed_count`。某条列表返回 `unavailable` 表示这次没查到，不能当成干净。

### 2.4 GreyNoise 扫描行为

看这个 IP 最近是否在扫全网、属于良性扫描还是可疑流量：

```bash
curl -s 'https://api.greynoise.io/v3/community/1.1.1.1'
```

`classification` 常见值：`benign`（已知良性扫描）、`unknown`（有扫描但来源不明）、空/无记录（近期没被观察到）。

## 3. 需要 API Key 的更准接口

适合批量、脚本化、要分数的场景。把 `YOUR_API_KEY` 换成自己的密钥。

### 3.1 AbuseIPDB（滥用举报置信度）

```bash
curl -G https://api.abuseipdb.com/api/v2/check \
  --data-urlencode "ipAddress=1.1.1.1" \
  -d "maxAgeInDays=90" \
  -H "Key: YOUR_API_KEY" \
  -H "Accept: application/json"
```

看 `abuseConfidenceScore`（0–100）：低于 10 较好，高于 30 建议弃用。免费额度大约每天 1000 次。

### 3.2 IPQualityScore（欺诈分 / 代理检测）

```bash
curl -s "https://ipqualityscore.com/api/json/ip/YOUR_API_KEY/1.1.1.1"
```

看 `fraud_score`：低于 15 低风险，15–30 中风险，高于 30 高风险。同时会标 VPN、代理、运营商 NAT。

### 3.3 ipdata（威胁分 / 黑名单列表）

```bash
curl -s "https://api.ipdata.co/1.1.1.1/threat?api-key=YOUR_API_KEY"
```

看 `trust_score`、`threat_score`、`is_vpn`、`is_proxy`、`is_datacenter`、`blocklists`。

### 3.4 VirusTotal

```bash
curl -s "https://www.virustotal.com/api/v3/ip_addresses/1.1.1.1" \
  -H "x-apikey: YOUR_API_KEY"
```

聚合多家安全引擎对这个 IP 的判定。

## 4. 本地 DNSBL 查询（不走第三方网站）

原理：把 IP 的四个 octet 倒过来，去对应黑名单 zone 查 A 记录。能解析到 `127.0.0.0/8` 表示上榜；`NXDOMAIN` 表示该列表未收录。

```bash
IP=1.1.1.1
REV=$(echo "$IP" | awk -F. '{print $4"."$3"."$2"."$1}')

dig +short ${REV}.zen.spamhaus.org
dig +short ${REV}.bl.spamcop.net
dig +short ${REV}.b.barracudacentral.org
dig +short ${REV}.cbl.abuseat.org
dig +short ${REV}.dnsbl.sorbs.net
```

测试地址 `127.0.0.2` 几乎总会命中，用来确认解析链路正常：

```bash
dig +short 2.0.0.127.bl.spamcop.net
```

部分列表（尤其 Spamhaus）会拒绝来自 8.8.8.8、1.1.1.1 的查询。查不到时用自己的递归 DNS，不要直接当成干净。

## 5. 网页版（不方便 curl 时）

| 用途 | 地址 |
|---|---|
| 多黑名单扫描 | https://mxtoolbox.com/blacklists.aspx |
| UCEPROTECT | http://www.uceprotect.net/rblcheck.php |
| IP 健康度 | https://ip.huzhihui.com |
| DNSBL 浏览器版 | https://hackmyip.com/blacklist |
| Cisco Talos | https://talosintelligence.com/reputation_center |
| VirusTotal | https://www.virustotal.com |

## 6. 怎么判断“纯净”

没有单一官方分数，交叉看这几项：

1. **类型**：住宅宽带优于机房/云厂商；VPN、代理、Tor 会被多数平台降权。
2. **黑名单**：Spamhaus、Barracuda、SpamCop、CBL 上榜会影响发信和账号风控。
3. **滥用分**：AbuseIPDB `abuseConfidenceScore`、IPQS `fraud_score`。
4. **扫描行为**：GreyNoise 显示近期大量探测，说明这个 IP 在对外扫端口。
5. **归属一致性**：国家、ASN、声称地区是否对得上。

典型组合：

```bash
IP="${1:-$(curl -fsS ifconfig.me)}"

echo "==== $IP ===="
curl -fsS "https://ip.huzhihui.com/api/ip/health?ip=${IP}&format=text"
echo
curl -fsS "https://hackmyip.com/api/blacklist?ip=${IP}"
echo
curl -fsS "https://api.greynoise.io/v3/community/${IP}"
echo
curl -fsS "https://ipinfo.io/${IP}"
```

保存成脚本后：`./check-ip.sh` 查本机，`./check-ip.sh 1.1.1.1` 查指定地址。

## 7. 注意

- 第三方结果是参考，各家平台自己的风控规则不会完全公开。
- IP 状态会变，一次干净不代表一直干净。
- 免费接口普遍有限流；批量巡检优先用有 Key 的 AbuseIPDB / IPQS。
- `unavailable` / 空结果表示这次没查到，不要当成通过。
- 对外贴结果前遮掉真实 IP 和精确位置。
