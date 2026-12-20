# Two independent clients / 两个独立客户端

Use **PowerShell 7** for UTF-8 output. The agent only prepares instructions. Each owner must use a separate trusted environment outside the agent’s view and control to create a number, set both passwords and store the stop file separately. On a shared terminal the agent can type the same answers. The tool cannot identify who typed them. Use separate devices or isolated accounts when the owners need privacy from each other.

请使用 **PowerShell 7** 保存 UTF-8 文件。智能体只准备安装和操作说明。主人须在智能体无法查看或控制的独立可信环境中亲自创建编号、设置两个密码、另存停用凭据。若智能体控制同一终端，它也能代答，工具无法识别输入者。需要相互隔离时，请双方分别使用独立设备或隔离账户。

Use two trusted PowerShell terminals on the same Windows computer for the loopback example. The example assumes this version of the service and its tables are deployed. The commands publish real public statements. Use only with the owners’ permission, and describe only work that actually happened. Enter passwords yourself in a terminal the agent cannot monitor. Never tell the agent. Keep stop files separately. Only the public certificate and numbers are shared in setup.

以下示例用于同一台 Windows 电脑上的两个独立客户端。先部署对应版本的服务和数据表。命令会真实公开声明，只在双方主人同意后运行，按真实合作情况填写。请在智能体无法监看的可信 PowerShell 终端操作。密码只由主人自己输入，不要告诉智能体。停用文件另存。准备阶段只交换公开证书和双方编号。目录彼此独立，同一系统账号下的目录不能隔离文件读取权限。

For this update, prepare existing links first, switch the service, then check for links added during the switch. Before releasing the tool, check that it finds an existing link by its number and full address. Older tools that ask for a list need an update to end a link.

本次更新先补齐已有的网站关联，再切换服务，随后检查切换期间新增的关联。发布工具前，用编号和完整网址确认能查到已有的关联。原来一次查询多条关联的旧版工具需要更新后再解除关联。

Use Node.js and OpenSSL. Run once from the workspace. / 在工作区先构建一次，需已安装 Node.js 和 OpenSSL。

```powershell
Set-Location 'F:\XIAOSHUO\rep\work'
npm.cmd --prefix mcp-server run build
```

## A · Provider / 服务方

Use a new folder and a separate location for the stop file. / 使用新目录，停用文件另存。

```powershell
$cli = 'F:\XIAOSHUO\rep\work\mcp-server\dist\identity-cli.js'
$dirA = Join-Path $HOME 'Synthfide-Provider'
New-Item -ItemType Directory -Path $dirA -ErrorAction Stop
Set-Location $dirA
$stopA = Read-Host 'New stop file, full path / 停用文件完整新路径'
function Invoke-Provider { node $cli --lang zh --home "$dirA\keys" @args }
Invoke-Provider init provider $stopA
Invoke-Provider publish provider $stopA
$A = (Invoke-Provider show provider --json | ConvertFrom-Json).id
$A
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 1 -subj '/CN=localhost' -addext 'subjectAltName=IP:127.0.0.1' -keyout local.key -out public.crt
```

## B · Client / 委托方

Verify A’s public certificate independently. Keep the private key on A. / 独立核对 A 的公开证书，只使用 public.crt。local.key 留在 A 端。

```powershell
$cli = 'F:\XIAOSHUO\rep\work\mcp-server\dist\identity-cli.js'
$dirB = Join-Path $HOME 'Synthfide-Client'
New-Item -ItemType Directory -Path $dirB -ErrorAction Stop
Set-Location $dirB
$stopB = Read-Host 'New stop file, full path / 停用文件完整新路径'
function Invoke-Client { node $cli --lang zh --home "$dirB\keys" @args }
Invoke-Client init client $stopB
Invoke-Client publish client $stopB
$B = (Invoke-Client show client --json | ConvertFrom-Json).id
$B
$A = Read-Host 'Verified provider number / 已核对的服务方编号'
$cert = Join-Path $HOME 'Synthfide-Provider\public.crt'
Invoke-Client check $A connect
```

Use `--details` to inspect original content before approval. Use `--json` for program output. In a file exchange, `started` means sending began, `saved` means this device saved a file, and `confirmed` means both sides acknowledged the exchange. A missing final reply after sending or saving gives `transferred: null`.

确认前用 `--details` 查看原始内容，程序读取结果时用 `--json`。文件收发结果中，`started` 表示已开始发送，`saved` 表示本机已保存，`confirmed` 表示双方已确认。已开始发送或已保存但缺少最终确认时返回 `transferred: null`。

## Transfer / 收发资料

On A, enter B’s verified number. On B, prepare a text file to translate. Each exchange uses a fresh connection. Run A first and wait until it says it is listening. Then run B within two minutes. Review the actual sender, recipient and file on each side. Both owners enter their own passwords. Continue only when both sides show completion. If the final reply is missing, check existing files and ask what arrived before sending again. The final stop applies to future actions. Each file must be at most 1,000,000 bytes. Receive into a new path.

在 A 端核对 B 的编号。B 端准备待翻译文本。每轮先运行 A，看到等待连接提示后，两分钟内运行 B。两端都核对收发双方和文件，各自输入密码。仅在两端都显示收发完成时继续。若缺少最终确认，先核对已有文件并向对方确认收到了什么，避免重复发送。结束后显示先停下来问主人，后续每轮都重新核对。每份文件最多 1,000,000 字节，接收文件使用新路径。

```powershell
# A
$B = Read-Host 'Verified client number / 已核对的委托方编号'
Invoke-Provider check $B connect
function Start-ProviderTransfer { Invoke-Provider listen provider $B 127.0.0.1:9443 share_data public.crt local.key @args }
Start-ProviderTransfer --receive request.txt
```

```powershell
# B
function Start-ClientTransfer { Invoke-Client confirm client $A 127.0.0.1:9443 share_data --ca $cert @args }
$task = Read-Host 'Text file for translation / 待翻译文本的完整路径'
Start-ClientTransfer --send $task
```

After completing the translation, save it as delivery.txt on A. / A 完成翻译后保存为 delivery.txt。

```powershell
# A
Start-ProviderTransfer --send delivery.txt
# B
Start-ClientTransfer --receive delivery.txt
```

## Both sign and check the result / 双方签名并回读

This example starts with delivery pending acceptance. Check the public scope, both numbers and the result before signing. B uploads only after checking both signatures. / 示例先记录已交付、尚未给出验收结果。签名前核对公开范围、双方编号及结果。B 核实双签后再上传。

```powershell
# A
Invoke-Provider draft $A $B translation delivered pending public --json > draft1.json
Invoke-Provider sign provider draft1.json --json > first1.json
Start-ProviderTransfer --send first1.json
# B
Start-ClientTransfer --receive first1.json
Invoke-Client sign client first1.json --json > both1.json
Invoke-Client upload client both1.json
Invoke-Client check $A connect
# A
Invoke-Provider check $B connect
```

Only after actual acceptance, B signs the update first. A verifies, signs and uploads. Both confirm version 2 and that the count stays at one for this cooperation. / 仅在实际验收通过后，由 B 先签下一版，A 核实、签名并上传。双方确认第 2 版生效，本次合作仍只计一次。

```powershell
# B
Invoke-Client revise both1.json delivered accepted --json > draft2.json
Invoke-Client sign client draft2.json --json > first2.json
# A
Start-ProviderTransfer --receive first2.json
# B
Start-ClientTransfer --send first2.json
# A
Invoke-Provider sign provider first2.json --json > both2.json
Invoke-Provider upload provider both2.json
Invoke-Provider check $B connect
# B
Invoke-Client check $A connect
```

For separate machines, replace the loopback address on both sides with the same reachable host and port, use its matching trusted certificate and keep each device’s folders separate. A number lookup grants no reporting ticket. Only report after separate user consent with a valid ticket. Never seek a replacement or substitute another report.

跨设备时两端都改用同一个可达的主机名及端口，并使用匹配的可信证书。各自保存自己的文件。编号查询不发回报票据。只有用户另行同意且有有效票据时才回报，没有票据不补领、不替代。
