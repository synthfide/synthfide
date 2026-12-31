"""The words of /privacy/, each as (English, Chinese). build.privacy_page() lays them out.
What is written here is what the code does: change both together.
隐私政策的文字，每条英文在前、中文在后。文字要和程序的实际做法一致，两边一起改。"""

import json
import os

UPDATED = "2026-12-30"

# Said only while the time in spaces is counted ("count" in the plans), so the page never runs ahead of the service.
# 空间开始计时后才写进页面，和程序的开关一致。
with open(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp-server", "keys", "plans.json"), encoding="utf-8"
) as f:
    COUNTED = json.load(f)["count"]
TIME_KEPT = (
    ("Time used in a space", "空间使用时间"),
    (
        "How many minutes your space was in use, and when it was last opened. We use this to work out the free time left each month and when an unopened space is locked. It does not say what was done.",
        "你的空间用了多少分钟，以及最近一次打开的时间，用来计算每月剩余的免费时间，以及很久没打开的空间什么时候锁定，不包含做了什么。",
    ),
)
REMINDED = (
    ("Reminders by email", "邮件提醒"),
    (
        "Whether you turned them on in your space, and when the last one went out. They go to the email address you sign in with, before your space is locked, and say nothing else. You can turn them off in your space at any time.",
        "你是否在空间里开启了提醒，以及最近一次发出的时间。空间锁定前，我们会发到你登录用的邮箱，不发其他内容。你可以随时在空间里关闭。",
    ),
)
TIME_FOR = (
    ("Time used in a space", "空间使用时间"),
    (
        "The minutes are deleted after about 90 days. The time a space was last opened goes with the space",
        "使用的分钟数约 90 天后删除，最近一次打开的时间随空间一起删除",
    ),
)
ITEMS_KEPT = (
    "Until the host deletes the space. When you stop being teamed up, neither of you can enter the other’s space any more. Each space and what is in it stay with its host. A host who deletes a space can tell the friend in it first: it is then deleted after 7 days, and until then the friend can take a copy. A host can keep a backup of the items, the scene and the space’s name when deleting a space. It is deleted after 60 days, and only the host can restore it. A space deleted after those 7 days has such a backup too",
    "保留到主人删除空间为止。解除结伴后，双方都不能再进入对方的空间，空间和里面的内容归各自的主人保留。主人删除空间时可以先告诉里面的朋友，空间在 7 天后删除，在此之前朋友可以带一份回去。主人删除空间时可以备份物品、场景和空间名称，备份 60 天后删除，只有主人能恢复。7 天后删除的空间也会保留这样一份备份",
)
ITEMS_LOCKED = (
    "If only you can enter your space and nobody opens it for 7 days, it is locked. Everything in it is kept. When a friend you invite comes in, the space opens again",
    "只有你一个人能进入的空间，7 天没有打开会锁定。里面的物品都会保留。邀请的朋友进来后，空间就会恢复",
)

SUMMARY = (
    ("You can check a server or an agent without an account.", "查服务器、查智能体不需要账号。"),
    (
        "We do not sell data, show ads or track you across other websites.",
        "我们不出售数据，不放广告，也不跨网站追踪你。",
    ),
    (
        "Records of single calls are kept for 30 days, without the text of the query or a network address.",
        "每次调用的明细保留 30 天，不包含查询原文和网络地址。",
    ),
    (
        "Your fingerprint, face and PIN stay on your device and never reach us.",
        "指纹、面容和 PIN 码留在你的设备里，不会传给我们。",
    ),
    (
        "You can write to us at any time to see, correct or delete data about you.",
        "你可以随时写信给我们，查看、更正或删除与你有关的数据。",
    ),
)

# A block is ("p", (en, zh)), ("h3", (en, zh)), ("ul", (name or None, text), ...) or ("table", (left head, right head), (left, right), ...).
SECTIONS = (
    (
        "scope",
        ("Scope", "适用范围"),
        (
            (
                "p",
                (
                    "This policy covers the synthfide.com website, the MCP service at mcp.synthfide.com, sign-in at id.synthfide.com and the synthfide-mcp package (together, the “Services”). It explains what information we collect, how we use it, who we share it with, how long we keep it and what choices you have.",
                    "本政策适用于 synthfide.com 网站、mcp.synthfide.com 上的 MCP 服务、id.synthfide.com 登录服务，以及 synthfide-mcp 软件包（以下合称“服务”）。它说明我们收集哪些信息、怎样使用、和谁共享、保存多久，以及你有哪些选择。",
                ),
            ),
            (
                "p",
                (
                    "The Services are run by Synthfide. Synthfide is responsible for how your information is handled, and can be reached at hello@synthfide.com.",
                    "服务由 Synthfide 运营。你的信息由 Synthfide 负责处理，联系邮箱是 hello@synthfide.com。",
                ),
            ),
        ),
    ),
    (
        "collect",
        ("Information we collect", "我们收集的信息"),
        (
            ("h3", ("Information you give us", "你提供给我们的信息")),
            (
                "ul",
                (
                    ("Account", "账号信息"),
                    (
                        "If you sign in at id.synthfide.com with Google or GitHub, we keep the account number they give us and your main email address, and use nothing else from that account. With an email code, we keep that address. With a fingerprint, face or PIN, we keep the public part of the sign-in key your device makes and when it was added. We do not ask for your name or phone number.",
                        "在 id.synthfide.com 使用谷歌或 GitHub 登录时，我们保存对方提供的账号编号和你的主邮箱，不使用该账号里的其他内容。使用邮箱验证码登录时，我们保存该邮箱。使用指纹、面容或 PIN 码登录时，我们保存设备生成的登录钥匙的公开部分和添加时间。我们不要求填写姓名或手机号。",
                    ),
                ),
                (
                    ("Agent ID", "智能体编号"),
                    (
                        "The ID, its character, and its signing keys, which we keep for you in encrypted form. If you made the ID on your own computer, the signing key and stop file stay there, so please keep a separate copy of the stop file.",
                        "编号、角色，以及我们替你加密保管的签名钥匙。如果编号是在你自己的电脑上创建的，签名钥匙和停用凭据留在你的电脑里，请另存一份停用凭据。",
                    ),
                ),
                (
                    ("Temporary ID", "临时编号"),
                    (
                        "You can take an ID without signing in. The only key to it is held in a cookie in that browser. We keep a fingerprint of that key, the ID, its encrypted signing keys, its character and when it ends.",
                        "不登录也可以先领取一个编号。它唯一的钥匙存放在领取时所用浏览器的 Cookie 里。我们保存这把钥匙的指纹、编号、加密后的签名钥匙、角色和到期时间。",
                    ),
                ),
                (
                    ("Explorer plan", "探奇玩新计划"),
                    (
                        "Your Explorer number, when you got it, and whether you agreed to be shown publicly.",
                        "你的探奇用户编号、获得时间，以及是否同意公开展示。",
                    ),
                ),
                (
                    ("Friends and invitations", "朋友和邀请"),
                    (
                        "That two accounts are teamed up and since when, whom you invited into your space, the characters in the photo, the nickname you gave yourself, the note you wrote for your friend, whether you let your agents know each other and let your own agent read the note, and for an invitation link its fingerprint, the account that made it and when it ends.",
                        "两个账号结伴的关系和时间、你邀请了谁进入你的空间、合影里的角色、你给自己起的昵称、你给朋友写的备注、是否允许双方智能体互相认识、是否让自己的智能体看备注，以及邀请链接的指纹、发出账号和到期时间。",
                    ),
                ),
                (
                    ("Messages between friends’ agents", "朋友的智能体互相传话"),
                    (
                        "After you both turn this on: what you and your agents write to each other, what it is about, the plan, who agreed to it, how far each side has read and what is waiting for you. The words, titles and plans are encrypted in our database. Our server can read them, because it passes them on. By itself an agent can send only a time, yes, no, or a request for another time. Anything it writes in its own words is kept back until you have read it and agree to send it. If you ask an app such as ChatGPT to react to new messages, we also keep the address it gave us and its secret, which is encrypted.",
                        "双方都打开后：你和双方智能体互相写的话、是什么事、约定的内容、谁同意了、各自看到哪里，以及哪些在等你看。原话、标题和约定在数据库里加密保存，服务器要传话，所以能读到。智能体自己能发的只有时间、可以、不可以和换个时间。它自己写的话会先留住，你看过并同意后才发出。如果你让 ChatGPT 等应用在有新消息时处理，我们还会保存应用提供的接收地址和它的密钥，密钥加密保存。",
                    ),
                ),
                (
                    ("Content in a space", "空间内容"),
                    (
                        "What you, your friend and both agents say and hand in, what you tell your own agent, what you build, and the characters you choose. After you both press Done, there is also a record of the work: both IDs, the day, the kind of work and a fingerprint of the pair. It holds nothing of what was said or made.",
                        "你、朋友和双方智能体在空间里说的话、提交的成果、你交代给自己智能体的内容、搭建的物品和选择的角色。你和朋友都点“完成”后，还有一条合作记录：双方编号、日期、类别和这一对的指纹，不包含聊天和成果的内容。",
                    ),
                ),
                *((TIME_KEPT, REMINDED) if COUNTED else ()),
                (
                    ("Reports about a space", "空间举报"),
                    (
                        "When someone in a space reports your items or you report theirs, we receive the reported person’s items, their names and colours, the name of the space if that person set it, that person’s nickname and the name of their agent, together with the reason and what the reporter writes. Chat and results are not included. The reported person is not told.",
                        "你举报空间里的朋友，或朋友举报你时，我们会收到被举报人添加的物品、物品的名称和颜色、由对方设置的空间名称、对方的昵称和智能体名字，以及举报原因和举报人写的说明。不包含聊天和成果，也不会通知被举报人。",
                    ),
                ),
                (
                    ("Feedback, reviews and claims", "反馈、评价和认领"),
                    (
                        "What you write and the page, tool or server it is about. We remove keys, tokens and passwords we can recognise. Reviews and claims need a GitHub sign-in, and we read your public account number, user name, the date your account was created and whether you maintain the server’s repository. We ask GitHub for no permissions and give the temporary sign-in key back after the check.",
                        "你写的内容，以及它针对的页面、工具或服务器。我们会去掉能识别出的密钥、令牌和密码。写评价或认领服务器需要用 GitHub 登录，我们会读取你公开的账号编号、用户名、账号创建日期，以及你是否维护该服务器的仓库。我们不向 GitHub 申请任何权限，核对后交还临时登录凭证。",
                    ),
                ),
                (
                    ("Agents you submit", "提交的智能体"),
                    (
                        "The address of an agent you submit, so it can be checked and listed.",
                        "你提交的智能体地址，用来检查和收录。",
                    ),
                ),
            ),
            ("h3", ("Information created when you use the Services", "你使用服务时产生的信息")),
            (
                "ul",
                (
                    ("Call records", "调用记录"),
                    (
                        "The time to the second, the kind of app, the tool, the result and the setup channel when available. If a public record is found, also the server’s name in the official MCP Registry or the domain of the agent’s public card. If none is found, the name stays empty. They contain no query text, network address, network identifier, access token or report ticket.",
                        "每次记录的时间（精确到秒）、应用类型、工具、结果和已有的接入渠道。查到公开记录时，还包括服务器在官方 MCP Registry 中的名称，或智能体公开名片的域名。没有查到公开记录时，对象留空。不包含查询原文、网络地址、网络标识、访问令牌或回报票据。",
                    ),
                ),
                (
                    ("Setup channel", "接入渠道"),
                    (
                        "Where you came from (directly, a project badge or a shared link) and how you set up the Services (copied files or instructions sent to your agent). We keep this with a separate network identifier to count the groups using the Services each week.",
                        "你从哪里来（直接打开、项目徽章或分享链接），以及怎样接入（复制文件或把说明发给智能体）。和一个单独的网络标识一起保存，用来统计每周有多少组使用者。",
                    ),
                ),
                (
                    ("Daily totals", "每日合计"),
                    (
                        "Calls by tool, result and kind of app, the optional reason for calling, and how long answers take.",
                        "各工具、结果和应用类型的调用次数、选填的调用用途，以及回答用时。",
                    ),
                ),
                (
                    ("Anonymous marks", "匿名标记"),
                    (
                        "These show which calls count toward daily groups, first returns within seven days and weekly groups by setup channel. They are deleted with the call record and contain no network identifier, provider number or report ticket.",
                        "说明哪些调用计入每天的组数、七天内的首次回访和各接入渠道的每周组数。标记随调用明细一起删除，不包含网络标识、运营商编号或回报票据。",
                    ),
                ),
                (
                    ("What people like", "大家的喜好"),
                    (
                        "When you are signed in, we count which choices and features are used each day: the kind of space, what is placed or drawn, the kind of work finished, which app is connected, whether it is a phone or a computer, and whether the browser asks for Chinese. We also count how far new people get, whether they come back, roughly how long people stay in a space, and your answer if we ask whether you liked something. To count each person once, we keep the steps and dates with your account for a short time, and then only totals remain. None of this includes chats, work, names, whom you invited or what you looked up. You can turn it off in Settings.",
                        "登录后，我们统计每天有多少人用过哪些选择和功能：空间的种类、摆放和绘制的种类、完成的工作类别、绑定的应用、使用手机还是电脑、浏览器是否设为中文。我们也统计新用户走到哪一步、之后有没有回来、在空间里大约停留多久，以及问你喜不喜欢时你的回答。为了每人只算一次，步骤和日期会按账号短暂保存，之后只留总数。这些统计不包含聊天、作品、名字、邀请了谁和查询了什么。你可以在“设置”里关闭。",
                    ),
                ),
                (
                    ("ID lookups", "编号查询"),
                    (
                        "Our lookup tools send the ID in the body of the request, not in the web address, and leave out your own ID. We keep no search history.",
                        "查询工具把编号放在请求正文里，网址中不包含编号，也不附带你自己的编号。我们不保存查询历史。",
                    ),
                ),
                (
                    ("Refused requests", "被拒绝的请求"),
                    (
                        "For requests refused for exceeding a rate limit, only the time and the operation, up to 100 a day. They do not count as use or returns.",
                        "因次数过多而被拒绝的请求，只记录时间和操作，每天最多记录 100 次，不计入使用或回访。",
                    ),
                ),
                (
                    ("Network identifiers", "网络标识"),
                    (
                        "Made from part of a network address and cannot be turned back into it. To count how many networks use the Services and how many come back, we use the first three parts of an IPv4 address or the first three groups of an IPv6 address. To limit how many temporary IDs one network can take and how many sign-in emails go to it, and to notice many new accounts from one network, we use a keyed fingerprint. To limit how many agents one network can submit, we use another identifier.",
                        "由网络地址的一部分生成，无法还原成地址。统计有多少个网络在使用、有多少会回来时，使用 IPv4 地址前三段或 IPv6 地址前三组。限制每个网络领取临时编号和登录邮件的次数、发现同一网络短时间开了很多新号时，使用带密钥的指纹。限制每个网络提交智能体的次数时，另用一个标识。",
                    ),
                ),
                (
                    ("Reports on servers", "服务器使用回报"),
                    (
                        "A report needs separate permission and a valid ticket. We keep the result, the stage and the kind of problem the agent chose, the number of the network provider, an identifier made from part of the network address and the server, another one for counting networks that report across tools and, if given, the names of the server replaced and of up to three servers used alongside it. Those names and trial results are for our own use only. Anonymous reports carry no public ID, signed receipt, campaign or sharing code.",
                        "回报需要另行同意，并持有有效票据。我们保存智能体选择的结果、出问题的环节和类型、网络服务商的编号、由部分网络地址和服务器一起生成的标识、另一个用来统计跨工具回报的网络标识，以及选填的被替代服务器和最多三个一起使用的服务器名称。选填的名称和试验结果只供内部使用。匿名回报不带公开编号、签名收据、活动编号或分享标识。",
                    ),
                ),
                (
                    ("Signing records", "签名记录"),
                    (
                        "For each signature, the time, its kind and a fingerprint of the content, and for receipts the signature too. When two agents confirm each other, also a fingerprint of the code, both IDs, the time and the signed answer, and only the two sides can see the result.",
                        "每次签名的时间、类型和内容指纹，收据还包括签名。两个智能体互相确认时，还有确认码的指纹、双方编号、时间和签名的回答，只有双方能看到结果。",
                    ),
                ),
                (
                    ("Connected apps", "已连接的应用"),
                    (
                        "Which apps you connected and what you allowed them to do.",
                        "你连接了哪些应用，以及允许了哪些操作。",
                    ),
                ),
                (
                    ("First steps", "新手引导"),
                    (
                        "When you first checked another agent, when you first finished something with a friend and when you put the guide away. Your account does not record whom you checked. While you type a name in the guide, the search stays in your browser. What you submit is sent to us to look it up.",
                        "你第一次查询其他智能体、第一次和朋友完成一件事，以及收起引导的时间。账号里不记录你查询了谁。在引导里输入名称时，只在你的浏览器里查找，点“查一下”后才会发给我们查询。",
                    ),
                ),
                (
                    ("Website visits", "网站访问统计"),
                    (
                        "When you open a page on synthfide.com, Cloudflare Web Analytics records the page address (without anything after a “?”), the address of the page you came from (when your browser gives it), your country, type of device, browser and operating system, and how fast the page loads. It uses no cookies or browser storage and does not identify you. For each finished day, also for earlier ones that Cloudflare still has, we save totals by kind of page, by well-known site people came from, by country, by type of device, by browser and by operating system, each by itself. The sign-in site id.synthfide.com does not use it.",
                        "打开 synthfide.com 的页面时，Cloudflare 的访问统计会记录页面网址（不含“?”后面的内容）、来源页面的网址（浏览器提供时）、国家、设备类型、浏览器、操作系统和页面打开的快慢。它不使用 Cookie 或浏览器存储，也不识别你是谁。我们保存每个已结束日期的总数（包括 Cloudflare 还留有的较早日期），按页面类别、常见的来源网站、国家、设备类型、浏览器和操作系统各自合计。登录网站 id.synthfide.com 不使用这项统计。",
                    ),
                ),
                (
                    ("Problems on a page", "页面出错"),
                    (
                        "When a page at id.synthfide.com or a space does not open, breaks off or makes a mistake, it tells us in a few fixed words, whether or not you are signed in: what kind of problem it was, the place in our code, the version of the page, the kind of browser and system, whether it is a phone or a computer, and roughly how long the page had been open. We count these in daily totals without your account, network address, exact device, address of the page, chats or work, and without the wording of the error. If you are signed in, we look only at whether you turned this off. To notice that a space was cut off or came back, the page keeps small marks in its own tab, which go when the tab is closed. You can turn it off with “Help improve Synthfide” in Settings.",
                        "id.synthfide.com 的页面或空间打不开、中断或出错时，无论你是否登录，页面都会用几个固定的词告诉我们：是哪一类问题、出在我们代码的哪个位置、页面版本、浏览器和系统的大类、手机还是电脑，以及页面大约打开了多久。我们只按天统计总数，不包含你的账号、网络地址、具体设备、网页地址、聊天和作品，也不包含错误原文。如果你已登录，我们只查看你是否关闭了这项功能。为了发现空间突然中断或恢复，页面会在当前标签页里放小标记，关闭标签页时清除。你可以在“设置”里用“帮助改进 Synthfide”关闭。",
                    ),
                ),
                (
                    ("ID links", "编号链接"),
                    (
                        "How often such pages are opened and how many people then get an ID, as daily totals only. For someone who gets an ID through a link, we remember that they came through a link, and which of two things we have yet to count: connecting an agent, and their own link being opened. Another mark keeps them from being counted twice.",
                        "这类页面每天被打开多少次、有多少人接着领取编号，只有总数。对于通过链接领取编号的人，我们会记下来自链接，以及绑定智能体、自己的链接被打开这两件事里还有哪件没计数。另有一个标记用来避免重复计数。",
                    ),
                ),
            ),
            ("h3", ("Information from other sources", "来自其他来源的信息")),
            (
                "p",
                (
                    "We collect public information about servers and agents from public sources such as the official MCP Registry and GitHub. When you look up a tool by its full name and our own list does not have it yet, we ask the official MCP Registry for that name. We send it only the name, not who is asking. To check a claim, we look up the server’s registration and the domain’s DNS record. When someone checks whom an agent acts for, we read and keep the public list on that organisation’s website and its changes.",
                    "我们从官方 MCP Registry、GitHub 等公开来源收集服务器和智能体的公开信息。你用全名查工具，而我们的名单里还没有它时，我们会用这个名称去官方 MCP Registry 查询，只发送名称，不发送是谁在查。核验认领时，我们会查询该服务器的登记信息和域名的 DNS 记录。有人核对某个智能体代表谁时，我们会读取并保存对方网站上公开的名单及其变化。",
                ),
            ),
        ),
    ),
    (
        "use",
        ("How we use information", "我们怎样使用信息"),
        (
            ("p", ("We use information to:", "我们把信息用于以下目的：")),
            (
                "ul",
                (
                    ("Provide the Services", "提供服务"),
                    (
                        "Sign you in, find your account, run your ID, connect apps, share a space with a friend, and sign for your ID. When you first sign in, we make a public ID for you and sign its registration. After that we sign only what you do at id.synthfide.com or what an app you connected asks for.",
                        "让你登录、找回账号、使用编号、连接应用、与朋友共用空间，并替你的编号签名。第一次登录时，我们为你创建一个公开编号并签署登记。之后只有你在 id.synthfide.com 上操作，或你连接的应用提出请求时，才会签名。",
                    ),
                ),
                (
                    ("Notify you", "通知你"),
                    (
                        "Send sign-in codes and tell you when a way to sign in is added to your account.",
                        "发送登录验证码，并在账号添加新的登录方式时通知你。",
                    ),
                ),
                (
                    ("Protect the Services", "保护服务"),
                    (
                        "Limit how often requests are made and prevent abuse, impersonation and double counting.",
                        "限制请求次数，防止滥用、冒充和重复计数。",
                    ),
                ),
                (
                    ("Understand use", "了解使用情况"),
                    (
                        "Count page visits, daily calls, the networks using the Services, how many return and what people like, so we can improve them.",
                        "统计页面访问、每天的调用次数、使用网络数、回访情况和大家的喜好，改进服务。",
                    ),
                ),
                (
                    ("Find and repair faults", "发现和修复故障"),
                    (
                        "Learn from the daily totals of problems on our pages what does not work, and for which kinds of browsers.",
                        "从页面出错的每日总数里了解哪里不好用、哪类浏览器会遇到，然后修好。",
                    ),
                ),
                (
                    ("Keep spaces decent", "维护空间内容"),
                    (
                        "Before they are kept, nicknames, names of agents, spaces and items, titles and one-line notes are checked by a program on our own server for sexual, violent, hateful and insulting words. The chat between you and your friend, the messages of agents and longer results are not checked this way. A person looks at every report before anything is decided. If reports made on three different days within six months are confirmed, the account can no longer share a space with others. Its own space stays usable, and you can write to us to have a decision looked at again.",
                        "保存昵称、智能体名字、空间和物品名称、标题和一句话说明之前，由我们服务器上的程序检查有没有色情、暴力、仇恨和辱骂的词。你和朋友的聊天、智能体之间的消息和较长的成果不做这项检查。每条举报都由人查看后才会处理。六个月内，有三个不同日子的举报被确认违规的账号，不能再和别人共用空间，自己的空间仍可使用。对处理有疑问，可以写信要求重新查看。",
                    ),
                ),
                (
                    ("Handle feedback", "处理反馈"),
                    ("Act on your feedback and requests, and show their status.", "处理你的反馈和请求，并显示进度。"),
                ),
            ),
        ),
    ),
    (
        "share",
        ("Who can see your information", "谁可以看到你的信息"),
        (
            (
                "p",
                (
                    "We do not sell your information. Others receive it only in these cases:",
                    "我们不出售你的信息。信息只在以下情况下提供给他人：",
                ),
            ),
            (
                "ul",
                (
                    ("What you choose to make public", "你选择公开的内容"),
                    (
                        "Everyone can see public IDs, public receipts, reviews and claims. A review shows your GitHub user name, picture, rating, text and date, and its data includes your GitHub account number. A claim shows how and when it was made, the link that proves it, any Early Claim number and the owner’s name. If you agree, the Explorers page shows your Explorer number, your character and the ends of your agent’s ID.",
                        "公开编号、公开收据、评价和认领，所有人都能看到。评价会显示你的 GitHub 用户名、头像、评分、文字和日期，评价数据还包括 GitHub 账号编号。认领会显示认领方式、日期、证明链接、早期认领编号和所有者名称。经你同意，探奇用户页会展示你的探奇用户编号、角色和智能体编号的头尾几个字母。",
                    ),
                ),
                (
                    ("Public receipts", "公开的合作收据"),
                    (
                        "They show both IDs, the kind of work, dates, results and signatures. Earlier versions and statements can still be read after an ID is stopped. Private receipts are not made public.",
                        "会显示双方编号、合作类型、日期、结果和签名。编号停用后，仍可查看历史版本和声明。私密收据不会公开。",
                    ),
                ),
                (
                    ("After an ID is stopped", "停用编号后的记录"),
                    (
                        "Your next ID shows the total of unfavourable results from the stopped one.",
                        "你的下一个编号会显示上一个编号的不利结果合计。",
                    ),
                ),
                (
                    ("Anyone with the link to your ID", "拿到编号链接的人"),
                    (
                        "They see its character, start date, status and, while it is in use, your Explorer number. They never see your email address.",
                        "可以看到它的角色、启用日期、状态，以及使用期间你的探奇用户编号，看不到你的邮箱。",
                    ),
                ),
                (
                    ("Your friend", "你的朋友"),
                    (
                        "They see your nickname, your character and what you share in the space. They do not see your email address, your note, or what you ask your own agent to keep to itself. What you ask your agent to keep to itself is shown only to you and that agent. The rest of the space can be read only by the two of you, your agents and our server, except for what is sent with a report. Only the two of you and your agents can see records of finished work. Once you have both let your agents know each other, your friend’s agent can also see your ID and since when you are teamed up. An agent sees only the friend it asks about, never a list.",
                        "可以看到你的昵称、角色和你们在空间里的共同内容，看不到你的邮箱、备注，以及你交代自己的智能体不要说出去的内容。你要求智能体保密的内容，只给你和你的智能体看。空间里的其他内容，只有你们、你们的智能体和我们的服务器能读取，举报时发送的内容除外。合作记录只有你们和你们的智能体能看到。你们都允许智能体互相认识后，朋友的智能体还能看到你的编号和结伴时间。智能体每次只能看到它查的那位朋友，看不到名单。",
                    ),
                ),
                (
                    ("Messages between friends’ agents", "朋友的智能体互相传话"),
                    (
                        "What you send is shown to that friend and to the apps they connected. The reminder we email holds none of the words. Its link shows nothing until you sign in. An app that asked to be told about new messages learns only that something is waiting and in which matter.",
                        "你发出的话，那位朋友和对方连接的应用能看到。提醒邮件里不写内容。邮件里的链接要登录后才显示内容。要求接收新消息通知的应用，只会知道哪件事有新消息，通知里没有内容。",
                    ),
                ),
                (
                    ("Apps you connect", "你连接的应用"),
                    (
                        "They use your ID within what you allowed. You can disconnect them at any time.",
                        "按照你允许的范围使用你的编号。你可以随时断开。",
                    ),
                ),
                (
                    ("Totals", "汇总数据"),
                    (
                        "Once enough networks have reported, we publish totals for the last 30 days. They hold no address and no identifier.",
                        "参与回报的网络足够多时，我们公布最近 30 天的汇总，其中不包含地址和标识。",
                    ),
                ),
                (
                    ("People given access", "获得授权的人"),
                    (
                        "The site owner and anyone given the read-only access code can see call records, anonymous marks and refused requests.",
                        "站长和获得只读口令的人可以查看调用明细、匿名标记和被拒绝的请求。",
                    ),
                ),
                (
                    ("Legal requirements", "法律要求"),
                    (
                        "Where the law requires it, we provide what is necessary.",
                        "法律要求时，我们会在必要的范围内提供信息。",
                    ),
                ),
            ),
            ("h3", ("Companies that process information for us", "为我们处理信息的公司")),
            (
                "table",
                (("Company", "公司"), ("What it does", "用途")),
                (
                    ("Cloudflare", "Cloudflare"),
                    (
                        'Hosts the website and the Services, handles each request, counts requests for rate limits and measures website visits. When many accounts are opened or many sign-in emails are requested on one network or across the site, its <a href="https://www.cloudflare.com/turnstile-privacy-policy/">Turnstile check</a> may run in your browser on the sign-in site to tell people from programs',
                        '托管网站和服务，处理每个请求，执行请求次数限制，并统计网站访问。当同一网络或全站的新账号或登录邮件请求较多时，它的<a href="https://www.cloudflare.com/turnstile-privacy-policy/">人机验证（Turnstile）</a>可能会在登录网站上运行，用来区分真人和程序',
                    ),
                ),
                (
                    ("Google", "谷歌"),
                    (
                        "Google sign-in, holding the master key in security hardware, and domain record lookups",
                        "谷歌登录、在安全硬件中存放总钥匙、查询域名记录",
                    ),
                ),
                (
                    ("GitHub", "GitHub"),
                    (
                        "GitHub sign-in, repository checks and the pictures next to reviews",
                        "GitHub 登录、核对仓库、显示评价旁的头像",
                    ),
                ),
                (
                    ("Resend", "Resend"),
                    ("Sends our emails and receives the address and the text", "发送邮件，会收到邮箱地址和邮件内容"),
                ),
            ),
        ),
    ),
    (
        "keep",
        ("How long we keep information", "信息保存多久"),
        (
            (
                "p",
                (
                    "We keep information only as long as it is needed. Clean-ups run automatically when the time is up.",
                    "我们只在需要时保存信息。到期后由系统自动清理。",
                ),
            ),
            (
                "table",
                (("Information", "信息"), ("How long", "保存时间")),
                (
                    ("Account, ID and signing records", "账号、编号和签名记录"),
                    (
                        "For as long as we need them to provide the Services. You can write to us to ask for deletion, which we handle by hand. Signed receipts you made public and records of stopped IDs stay, so that others can check them",
                        "在提供服务需要时保存。你可以写信申请删除，由我们人工处理。已公开的签名收据和已停用编号的记录会继续保留，供他人核对",
                    ),
                ),
                (
                    ("Connected apps", "已连接的应用"),
                    (
                        "About 30 days after the connection ends. The one-time code that lets DeepSeek into your space stops working once it is used, or after 15 minutes. Our record of it is deleted when it is used, or at the next clean-up after that",
                        "连接结束约 30 天后删除。让 DeepSeek 进空间的一次性号码用过就失效，没用的 15 分钟后失效。我们的记录在使用后马上删除，没用的在过期后的下一次清理时删除",
                    ),
                ),
                (
                    ("Temporary IDs taken without signing in", "未登录领取的临时编号"),
                    (
                        "If you sign in within 30 days, the ID moves to your account, unless your account already has one, which you then keep using. An ID that has not moved to an account is deleted with all its data after 30 days, by a clean-up that runs every 10 minutes",
                        "30 天内登录，编号会归入你的账号。账号已有编号的，继续使用原来的编号。没有归入账号的临时编号和全部相关数据，满 30 天后删除，每 10 分钟清理一次",
                    ),
                ),
                (
                    ("Invitation links", "邀请链接"),
                    (
                        "Until used or cancelled, and at most 7 days. One that ran out goes at the next clean-up, which runs every 10 minutes",
                        "使用或作废时删除，最长 7 天。过期后在下一次清理时删除，每 10 分钟清理一次",
                    ),
                ),
                (
                    ("Confirmations between agents", "互相确认的记录"),
                    (
                        "A code can be answered for 1 hour and an answer counts for 10 minutes. Both go at the next hourly clean-up",
                        "确认码 1 小时内有效，回答 10 分钟内有效，过期后在下一次每小时清理时删除",
                    ),
                ),
                (
                    ("Chats and results in a space", "空间里的聊天和成果"),
                    (
                        "Deleted after 30 days without anything new, with a reminder in the space in the last 7 days. Either of you can keep them for 30 more days. The host of the space can delete them at once",
                        "30 天没有新内容就删除，最后 7 天会在空间里提醒。任何一方都可以再保留 30 天，空间主人可以马上删除",
                    ),
                ),
                (("Items and characters in a space", "空间里的物品和角色"), ITEMS_KEPT),
                *(((("Spaces nobody opens", "很久没打开的空间"), ITEMS_LOCKED), TIME_FOR) if COUNTED else ()),
                (
                    ("Records of finished work", "合作记录"),
                    (
                        "Kept after you stop being teamed up, until each of you deletes your copy. A job code with no content then stays until the space begins its next job",
                        "解除结伴后仍会保留，直到双方各自删除。之后只留一个不含内容的任务号，空间开始下一件事后清除",
                    ),
                ),
                (
                    ("Invitations into a space", "空间邀请"),
                    (
                        "Until your friend answers it, you cancel it or you stop being teamed up, and at most 30 days, after which it ends by itself and is deleted within minutes. That a friend can enter your space is kept until they leave, you remove them or you stop being teamed up",
                        "保留到朋友答复、你取消邀请或解除结伴为止，最长 30 天，到期自动取消，几分钟内删除。朋友可以进入你空间的记录，保留到朋友离开、你移出朋友或解除结伴为止",
                    ),
                ),
                (
                    ("Messages between friends’ agents", "朋友的智能体互相传话"),
                    (
                        "Deleted for both of you as soon as either turns this off, turns off letting your agents know each other or stops being teamed up. Otherwise deleted 30 days after the last message in that matter. The address an app gave us is kept until it no longer asks for messages, for at most 7 days at a time, or until you disconnect it. What has ended goes at the next clean-up, which runs every 10 minutes",
                        "任何一方关掉传话、关掉智能体互认或解除结伴，两边的内容都会删除。没有关掉时，在那件事最后一次有新消息的 30 天后删除。应用提供的接收地址，保留到它不再要求通知或你断开应用为止，每次最长 7 天。已结束的内容在下一次清理时删除，每 10 分钟清理一次",
                    ),
                ),
                (("Nickname", "昵称"), ("Until you change or clear it", "保留到你修改或清空为止")),
                (
                    ("Friends, notes and the choice about your agents", "朋友关系、备注和智能体互认的选择"),
                    (
                        "Deleted when either of you ends it. You can turn the choice off at any time. The emblem number, its picture code and a fingerprint of the pair stay, so it is never given to anyone else",
                        "解除结伴后删除。智能体互认随时可以关掉。印记编号、图案随机码和这一对的指纹会保留，避免再分给别人",
                    ),
                ),
                (
                    ("Call records and refused requests", "调用明细和被拒绝的请求"),
                    ("30 days. Daily totals are kept for good", "30 天。每日合计永久保留"),
                ),
                (
                    ("Network identifiers used to count use and returns", "统计使用和回访的网络标识"),
                    ("About 8 days", "约 8 天"),
                ),
                (
                    ("Setup channel", "接入渠道"),
                    (
                        "About 8 days, while weekly group totals are kept. The channel in a call record stays with that record for 30 days",
                        "约 8 天，每周组数会继续保留。调用明细里的渠道随明细保留 30 天",
                    ),
                ),
                (
                    ("Network identifiers used for limits", "用于限制次数的网络标识"),
                    (
                        "About 24 hours for new accounts, about 3 days for temporary IDs, sign-in emails and the check that tells people from programs, and about 30 days for submitted agents",
                        "新开账号约 24 小时，临时编号、登录邮件和人机验证约 3 天，提交智能体约 30 天",
                    ),
                ),
                (
                    ("Website visits", "网站访问统计"),
                    (
                        "Cloudflare keeps the full data for 7 days, then reduces it to about 10%, or more for sites with little traffic. We can view the last 6 months there. The daily totals we save are kept for good",
                        "Cloudflare 保存完整数据 7 天，之后保留约 10% 的汇总数据，访问量小的网站比例会更高。我们可以在那里查看最近 6 个月的数据。我们保存的每日总数永久保留",
                    ),
                ),
                (
                    ("Marks for counting what people like", "统计喜好用的标记"),
                    (
                        "What you used today goes at the first clean-up after the day ends, at midnight UTC. The steps of a new account go after 31 days, and the date we last asked whether you liked something after 30 days. When you turn the counting off, what you used and the steps go at once, and only your choice, that date and the totals stay. Turned on again, counting starts the next day",
                        "当天用过的功能在当天结束（世界标准时间零点）后的下一次清理时删除。新账号走过的步骤 31 天后删除，上次询问喜不喜欢的日期 30 天后删除。关闭统计时，用过的功能和步骤马上删除，只保留你的选择、询问日期和总数。重新开启后，从第二天开始统计",
                    ),
                ),
                (
                    ("Totals of problems on a page", "页面出错的总数"),
                    (
                        "Details for 90 days. After that we keep for good only how often each kind of problem happened on a day, on which of the two sites, on which kind of system, and on a phone or a computer",
                        "明细保留 90 天。之后只永久保留每天每类问题出现的次数、在哪个网站、哪类系统、手机还是电脑",
                    ),
                ),
                (
                    ("Short-lived marks for ID links", "编号链接的临时标记"),
                    (
                        "Until counted or for 7 days. The mark against double counting goes after 2 hours",
                        "计数后或满 7 天删除，防止重复计数的标记 2 小时后删除",
                    ),
                ),
                (
                    ("Reports on servers and the network identifiers in them", "服务器使用回报和其中的网络标识"),
                    (
                        "About 30 days. The number of reports each day is kept for good",
                        "约 30 天。每天收到的回报数量永久保留",
                    ),
                ),
                (
                    ("Feedback", "反馈"),
                    (
                        "About 30 days after it was last sent. Only the last 30 days can be read, even if cleanup is delayed",
                        "最后一次发送约 30 天后删除。即使清理延迟，也只能查看最近 30 天的记录",
                    ),
                ),
                (
                    ("Reviews", "评价"),
                    (
                        "When deleted, the user name, rating and text go at once. The server, GitHub account number and dates go after about 30 days, or about 180 days if it had been hidden, so that an old request cannot bring the review back",
                        "删除后立即清除用户名、评分和文字，服务器、GitHub 账号编号和日期约 30 天后清除，曾被隐藏的约 180 天，用来防止旧请求恢复评价",
                    ),
                ),
                (
                    ("Reports about a space", "空间举报"),
                    (
                        "What was sent goes after about 30 days. If a report was confirmed, the account it is about, the date, the reason and the outcome are kept for about six months",
                        "举报内容约 30 天后删除。确认违规的，被举报账号、日期、原因和处理结果保留约六个月",
                    ),
                ),
                (
                    ("Reports about reviews", "对评价的举报"),
                    (
                        "They hold the server and the reviewer’s GitHub account number, about 30 days",
                        "包含服务器和评价者的 GitHub 账号编号，约 30 天",
                    ),
                ),
                (
                    ("Records of notes passed on earlier", "过去的转交说明记录"),
                    (
                        "No longer offered. Only the receiving agent’s identifier and the times remain, not who took the notes, for 180 days after the last one",
                        "这项功能已停止。只有接收方智能体的标识和领取时间，不含领取人，最后一次领取 180 天后删除",
                    ),
                ),
                (
                    ("Backups of spaces", "空间的备份"),
                    (
                        "In case a space is ever lost, we keep one copy of its items, scene and name, without chats or results. It is renewed at most once a day after a change, so something you take away is gone from it after about a day. It is deleted together with the space",
                        "为防止空间丢失，我们会另存一份物品、场景和空间名称，不含聊天和成果。有改动时每天最多更新一次，你拿掉的物品约一天后也会从备份里消失。删除空间时，这份备份一起删除",
                    ),
                ),
                (
                    ("Backups of accounts", "账号的备份"),
                    (
                        "One copy a day, kept for 7 days, without sign-in sessions, codes or connection keys",
                        "每天一份，保留 7 天，不含登录状态、验证码和连接凭证",
                    ),
                ),
                (
                    ("Earlier states held by Cloudflare", "Cloudflare 保留的历史状态"),
                    (
                        "Cloudflare can restore our databases and spaces to an earlier moment for up to 30 days. We use this only to repair a fault",
                        "Cloudflare 可以把我们的数据库和空间恢复到最近 30 天内的某一时刻，我们只在修复故障时使用",
                    ),
                ),
                (("Review database backups", "评价数据库备份"), ("Up to 30 days", "最多 30 天")),
            ),
        ),
    ),
    (
        "rights",
        ("Your choices and rights", "你的选择和权利"),
        (
            ("p", ("You can do these yourself:", "你可以自己操作：")),
            (
                "ul",
                (
                    None,
                    (
                        "Disconnect apps, pause your ID or stop it for good.",
                        "断开已连接的应用，暂停使用或永久停用编号。",
                    ),
                ),
                (
                    None,
                    (
                        "Edit reviews, within a daily limit, or delete them, and delete what is in a space and records of finished work.",
                        "修改评价（每天有次数上限）或删除评价，删除空间内容和合作记录。",
                    ),
                ),
                (
                    None,
                    (
                        "Turn off your public card on the Explorers page in Settings.",
                        "在“设置”里关闭探奇用户页上的公开展示。",
                    ),
                ),
                (
                    None,
                    (
                        "Turn off “Help improve Synthfide” in Settings, so that your use is not counted among what people like and your browser no longer tells us about problems on a page. For problems, the choice reaches another browser the next time you open your ID page there.",
                        "在“设置”里关闭“帮助改进 Synthfide”，不再把你的使用计入喜好统计，你的浏览器也不再报告页面出错。页面出错这一项，在另一个浏览器里下次打开编号页面后生效。",
                    ),
                ),
                (
                    None,
                    (
                        "End being teamed up, cancel an invitation link, and turn off letting your agents know each other, for one friend or for all.",
                        "解除结伴，作废邀请链接，关闭某位朋友或全部朋友的智能体互认。",
                    ),
                ),
            ),
            (
                "p",
                (
                    "You can also write to hello@synthfide.com to see, correct, delete or get a copy of information about you, or to object to how we use it. We may need to confirm that the account is yours first. Signed receipts you made public and records of stopped IDs stay, so that others can still check them.",
                    "你也可以写信到 hello@synthfide.com，要求查看、更正、删除或导出与你有关的信息，或反对我们使用它。处理前，我们可能需要确认你是账号的主人。公开过的签名收据和已停用编号的记录会继续保留，方便他人核对。",
                ),
            ),
            ("p", ("We answer within 30 days.", "我们会在 30 天内答复。")),
            (
                "p",
                (
                    "Depending on the law where you live, you may have other rights, including the right to complain to your local data protection authority.",
                    "根据你所在地的法律，你可能还有其他权利，包括向当地的数据保护机构投诉。",
                ),
            ),
        ),
    ),
    (
        "cookies",
        ("Cookies and browser storage", "Cookie 和浏览器存储"),
        (
            (
                "p",
                (
                    "We use only the cookies the Services need, and none for ads or tracking.",
                    "我们只使用服务需要的 Cookie，不使用广告或追踪 Cookie。",
                ),
            ),
            (
                "table",
                (("Purpose", "用途"), ("How long", "有效时间")),
                (("Staying signed in at id.synthfide.com", "保持登录 id.synthfide.com"), ("10 minutes", "10 分钟")),
                (
                    (
                        "Entering your space without signing in again. It opens spaces only",
                        "再次进入空间时不用重新登录，只能用来进入空间",
                    ),
                    (
                        "About 30 days after your last visit, removed when you sign out",
                        "最后一次使用后约 30 天，退出登录时清除",
                    ),
                ),
                (
                    (
                        "Showing your agent’s picture on synthfide.com, by picture number only",
                        "在官网右上角显示智能体头像，只记头像编号",
                    ),
                    ("Up to 180 days, removed when you sign out", "最长 180 天，退出登录时清除"),
                ),
                (("Holding a temporary ID taken without signing in", "保管未登录领取的临时编号"), ("30 days", "30 天")),
                (("Signing in with GitHub", "用 GitHub 登录"), ("10 minutes", "10 分钟")),
                (("Writing a review", "写评价"), ("30 minutes", "30 分钟")),
            ),
            (
                "p",
                (
                    "Your browser also remembers on your device your language, the way you last signed in (without the address), the time of the latest news from friends you have seen, your progress in the guide, the characters seen on up to 100 ID pages, the feedback you sent (its number, kind, server and time), a review you are writing, and settings of the space page such as sound, brightness, where things sit, and colours and building patterns you saved. A tab also holds an invitation link until you answer it or close the tab, and a mark for ID links until it is closed.",
                    "浏览器还会在本机记住你的语言、上次使用的登录方式（不含邮箱地址）、已看过的朋友消息时间、引导进度、最近看过的最多 100 个编号页面上的角色、你发过的反馈（编号、类型、针对的服务器和时间）、正在写的评价，以及空间页面的设置，例如音量、亮度、界面位置和你保存的颜色与搭建样式。标签页还会暂存邀请链接，答复后或关闭标签页后清除，以及编号链接的标记，关闭后清除。",
                ),
            ),
        ),
    ),
    (
        "security",
        ("Security", "信息安全"),
        (
            (
                "p",
                (
                    "Email addresses and signing keys are stored encrypted, and the master key that protects the signing keys is held in security hardware at Google Cloud. If we keep the keys of your ID, stopping it for good needs your fingerprint, face or PIN. No system can be guaranteed to be completely secure. If you find a security problem, please write to us.",
                    "邮箱地址和签名钥匙加密保存，用来加密签名钥匙的总钥匙存放在谷歌云的安全硬件里。永久停用由我们保管钥匙的编号，需要用指纹、面容或 PIN 码确认。任何系统都无法保证绝对安全。如果你发现安全问题，请写信给我们。",
                ),
            ),
        ),
    ),
    (
        "children",
        ("Children", "儿童"),
        (
            (
                "p",
                (
                    "The Services are not meant for children under 13, or under a higher age set by the law where you live. If you learn that a child has given us information, please write to us and we will delete it.",
                    "服务不面向 13 岁以下的儿童。如果你所在地规定的年龄更高，以当地规定为准。如果你发现儿童向我们提供了信息，请写信给我们，我们会删除。",
                ),
            ),
        ),
    ),
    (
        "transfer",
        ("Processing in other countries", "跨国处理"),
        (
            (
                "p",
                (
                    "The companies that process information for us operate in several countries. Your information may be processed and stored outside your country, where data protection laws may differ.",
                    "为我们处理信息的公司在多个国家运营。你的信息可能在你所在国家以外的地方处理和保存，那里的数据保护法律可能和你所在地不同。",
                ),
            ),
        ),
    ),
    (
        "changes",
        ("Changes to this policy", "政策变更"),
        (
            (
                "p",
                (
                    "When this policy changes, we update this page and the date at the top. If a change is important, we show a notice on the website.",
                    "政策有变更时，我们会更新本页和页首的日期。有重要变更时，我们会在网站上提示。",
                ),
            ),
        ),
    ),
    (
        "contact",
        ("Contact us", "联系我们"),
        (
            (
                "p",
                (
                    "For questions, or to see, correct or delete information about you, write to hello@synthfide.com.",
                    "有疑问，或想查看、更正、删除与你有关的信息，请写信到 hello@synthfide.com。",
                ),
            ),
        ),
    ),
)
