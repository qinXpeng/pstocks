
要求：
1. stocks代码，需要前端展示出以下tab 3日累计涨幅(默认>=18%)，5日累计涨幅(默认>=33%), 10日累计涨幅(默认>=50%), 30日累计涨幅(默认>=50%), 60日累计涨幅(默认>=80%)
的股票，接口使用下列futu的网页抓包接口，cookie是登录的cookie，打开网页后要是能自动获取www.futunn.com的cookie就更好了，不需要手动更新。
2. 每个tab的默认涨幅支持设置，然后确认可以重新拉取数据
3. 支持一键导出，导出上面数据 并写好prompt(大概是这些涨幅的股票 大概热点板块， 趋势是什么，晒出top股票分析上涨原因等等) 我需要粘贴给AI 分析， 数据格式定义好 方便AI识别。

```bash
curl 'https://www.futunn.com/quote-api/quote-v2/get-screener-list' \
  -H 'accept: application/json, text/plain, */*' \
  -H 'accept-language: zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7' \
  -H 'content-type: application/json' \
  -b 'cipher_device_id=1778408246656679; _gcl_au=1.1.316889368.1778408257; _twpid=tw.1778408257283.428409757607105818; _ss_pp_id=1249108dabaade11f511778379457748; _mg_ckp=eyJja1RrZERGIjoiIn0=; __mguid_=f8d3c03fa0334961883efee0168cc730; _fbp=fb.1.1778408261857.66609116563964060; _tt_enable_cookie=1; _ttp=01KR8P92NP02351NS0XFB67E2Q_.tt.1; _yjsu_yjad=1778408264.da878e1a-3020-4b57-b87d-df78809d260b; __qca=P1-9cb18248-1a10-4f89-a1fa-495a9c5cc197; _ga_76MJLWJGT4=GS2.2.s1778408268$o1$g0$t1778408270$j58$l0$h0; _td=323ea76b-f5e0-40ab-9ee0-eba2c886070c; ttcsid_D0QOPQRC77U7M2KJAGJG=1778423184931::cXRFdpmkg43SH8N-7OIq.2.1778423184931.0; ttcsid_D4DUI6JC77UA35RT1N4G=1778423184931::MboP_KgdTYFpptx3R-fy.2.1778423184931.0; ttcsid_D4E40SBC77UA35RT20JG=1778423184931::vgmWEA3imE6IH0rmo8R4.2.1778423184931.0; ttcsid_D7B154JC77U88C4AAB1G=1778423184932::3MUXmlXIsumLaezWUpTC.2.1778423184932.0; ttcsid=1778423179087::C4uuRIV5tiVeuBCeuGvL.2.1778423184932.0::1.-16795.1511::5907.5.532.236::0.0.0; _rdt_uuid=1778408257381.2100f1ed-ef19-4369-a3fd-759943817417; _ga_ZDJSDWKJ3P=GS2.1.s1778423185$o2$g1$t1778423186$j59$l0$h285540452; csrfToken=ldr2pz2EYXKxsmLdEpHPvMJR; locale=zh-cn; locale.sig=eVtJzhiDzMABPIvfa_Sa-au5krEj-s_mhZ9m_Dq3tvg; Hm_lvt_f3ecfeb354419b501942b6f9caf8d0db=1778423186,1778646491,1780932185; HMACCOUNT=39BC364CA6AB0F40; _gid=GA1.2.16501683.1780932186; _ga_NTZDYESDX1=GS2.2.s1780932207$o3$g0$t1780932207$j60$l0$h0; _ga=GA1.1.1966688162.1778408264; _uetsid=0005e4a0634e11f183f08d95ca689db3; _uetvid=781094d04c5911f1a3bc7957a6394472|16xc1l0|1778423182925|1|1|bat.bing.com/p/insights/c/a; _clck=2nib9n%5E2%5Eg6q%5E0%5E2321; _clsk=ps3q5o%5E1780932213999%5E1%5E1%5El.clarity.ms%2Fcollect; uid=35719632; web_sig=ggyb2SdrQUQTXPNq4XgspBNOGiLQI%2B2BopVAijoBAifjFP5t0Ezo6ZZKNePzAqNCK2K2aLFdBsM6I1LckfZn737yPQU7WGhYHNR3RCa0mI3ynnEEyQSW%2BiD4nuXF3qtXShBiHBnr36NMPysYYas%2FZ1GavapRvgYbCdrPzH3krvk%3D; ci_sig=AOl5zrgvOsyscZbcNGpUNRUVB8VhPTEwMDAwNTM4JmI9MjAxMTM2Jms9QUtJRFZvdWxPbGNoS2lxUmxxbFlKcDhCMWFDYW1qYmM5U2JxJmU9MTc4MzUyNDI4NCZ0PTE3ODA5MzIyODQmcj01MTg2NTcwODQmdT0mZj0%3D; _ga_XECT8CPR37=GS2.1.s1780932186$o3$g1$t1780932285$j60$l0$h0; _ga_370Q8HQYD7=GS2.1.s1780932186$o3$g1$t1780932285$j60$l0$h0; _ga_K1RSSMGBHL=GS2.1.s1780932207$o3$g1$t1780932285$j60$l0$h0$d1aACGj6aMlViijLVaVb4PZ58mpiy7zBruA; _ga_EJJJZFNPTW=GS2.1.s1780932186$o3$g1$t1780932285$j22$l0$h0; Hm_lpvt_f3ecfeb354419b501942b6f9caf8d0db=1780932289; ftreport-jssdk%40session={%22distinctId%22:%22ftv1yUT2DhqPfFve/oYJnnkff/sm2RIZsGZRv9EjFb8pS2EF0RKRpxL6Ny3F/2+ZY8Nc%22%2C%22firstId%22:%22ftv1nKOUaGl1HswMDUN0Qa3J5YkUrkT8JPPGqALxo8ePzsIArEPcqubvzjd4r7JKJ/M3%22%2C%22latestReferrer%22:%22https://www.futunn.com/screener?chain_id=2WVeIZDDZGI5sF.1l2dnis&global_content={%5C%22promote_id%5C%22%253A13766%2C%5C%22sub_promote_id%5C%22%253A1%2C%5C%22f%5C%22%253A%5C%22nn%252F%5C%22%2C%5C%22b%5C%22%253A%5C%22Tab_%E4%B8%89%E7%BA%A7_Markets-Trading%20Tools-Investment%20Themes%5C%22}%22}' \
  -H 'futu-x-csrf-token: ldr2pz2EYXKxsmLdEpHPvMJR' \
  -H 'origin: https://www.futunn.com' \
  -H 'priority: u=1, i' \
  -H 'quote-token: 1f7cb51dc5' \
  -H 'referer: https://www.futunn.com/screener?chain_id=2WVeIZDDZGI5sF.1l2dnis&global_content=%7B%22promote_id%22%3A13766,%22sub_promote_id%22%3A1,%22f%22%3A%22nn%2F%22,%22b%22%3A%22Tab_%E4%B8%89%E7%BA%A7_Markets-Trading%20Tools-Investment%20Themes%22%7D' \
  -H 'sec-ch-ua: "Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"' \
  -H 'sec-ch-ua-mobile: ?0' \
  -H 'sec-ch-ua-platform: "Windows"' \
  -H 'sec-fetch-dest: empty' \
  -H 'sec-fetch-mode: cors' \
  -H 'sec-fetch-site: same-origin' \
  -H 'user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36' \
  --data-raw '{"exchanges":[3000000,3000001,3000004,10000992],"plates":[],"values":[{"key":"change-changeCumulative","value":{"period":5,"min":33,"max":null}}],"isWatch":false,"market":4,"dataFrom":0,"dataMaxCount":50,"extendsRetrie":true,"sort":{"key":"changeRatio","order":"desc"},"accountStatus":false}'
```

request参数
{"key":"change-changeCumulative","value":{"period":5,"min":33,"max":null}} 这个表示累计5日 >= 涨幅33%的股票

response:
```json
{
    "code": 0,
    "message": "成功",
    "data": {
        "list": [
            {
                "stockId": "84116936180709",
                "marketLabel": "SH",
                "stockCode": "688549",
                "name": "中巨芯-U",
                "price": "19.19",
                "markcap": "283.49亿",
                "changeRatio": "20.01",
                "change": "3.20",
                "volume": "1.58亿"
            },
            {
                "stockId": "64686504745253",
                "marketLabel": "SZ",
                "stockCode": "300197",
                "name": "节能铁汉",
                "price": "3.02",
                "markcap": "89.55亿",
                "changeRatio": "19.84",
                "change": "0.50",
                "volume": "6.73亿"
            },
            {
                "stockId": "83502755857339",
                "marketLabel": "SH",
                "stockCode": "688507",
                "name": "索辰科技",
                "price": "225.11",
                "markcap": "200.59亿",
                "changeRatio": "17.58",
                "change": "33.66",
                "volume": "1285.18万"
            },
            {
                "stockId": "82295870046978",
                "marketLabel": "SH",
                "stockCode": "688322",
                "name": "奥比中光-W",
                "price": "144.17",
                "markcap": "578.33亿",
                "changeRatio": "14.37",
                "change": "18.11",
                "volume": "4234.67万"
            },
            {
                "stockId": "83468396033599",
                "marketLabel": "SH",
                "stockCode": "603135",
                "name": "中重科技",
                "price": "15.43",
                "markcap": "97.87亿",
                "changeRatio": "9.98",
                "change": "1.40",
                "volume": "7542.36万"
            },
            {
                "stockId": "52969833261971",
                "marketLabel": "SH",
                "stockCode": "600403",
                "name": "大有能源",
                "price": "8.95",
                "markcap": "213.98亿",
                "changeRatio": "9.95",
                "change": "0.81",
                "volume": "2.16亿"
            },
            {
                "stockId": "81071804980368",
                "marketLabel": "SZ",
                "stockCode": "301072",
                "name": "中捷精工",
                "price": "30.99",
                "markcap": "32.55亿",
                "changeRatio": "9.24",
                "change": "2.62",
                "volume": "1142.73万"
            },
            {
                "stockId": "83515640758866",
                "marketLabel": "SH",
                "stockCode": "688146",
                "name": "中船特气",
                "price": "252.18",
                "markcap": "1335.07亿",
                "changeRatio": "9.12",
                "change": "21.07",
                "volume": "2485.39万"
            },
            {
                "stockId": "79383882219985",
                "marketLabel": "SH",
                "stockCode": "688017",
                "name": "绿的谐波",
                "price": "428.25",
                "markcap": "785.11亿",
                "changeRatio": "8.97",
                "change": "35.25",
                "volume": "2904.08万"
            },
            {
                "stockId": "88235809817832",
                "marketLabel": "SH",
                "stockCode": "688808",
                "name": "联讯仪器",
                "price": "2295.00",
                "markcap": "2356.20亿",
                "changeRatio": "6.99",
                "change": "150.00",
                "volume": "193.69万"
            },
            {
                "stockId": "48962628774767",
                "marketLabel": "SH",
                "stockCode": "600367",
                "name": "红星发展",
                "price": "52.83",
                "markcap": "180.22亿",
                "changeRatio": "6.73",
                "change": "3.33",
                "volume": "6321.99万"
            },
            {
                "stockId": "66494685976991",
                "marketLabel": "SZ",
                "stockCode": "300319",
                "name": "麦捷科技",
                "price": "23.14",
                "markcap": "205.39亿",
                "changeRatio": "3.86",
                "change": "0.86",
                "volume": "2.51亿"
            },
            {
                "stockId": "79869213525084",
                "marketLabel": "SH",
                "stockCode": "688668",
                "name": "鼎通科技",
                "price": "391.78",
                "markcap": "545.63亿",
                "changeRatio": "-1.06",
                "change": "-4.19",
                "volume": "871.18万"
            },
            {
                "stockId": "84056807251544",
                "marketLabel": "SZ",
                "stockCode": "301528",
                "name": "多浦乐",
                "price": "90.11",
                "markcap": "55.78亿",
                "changeRatio": "-1.79",
                "change": "-1.64",
                "volume": "388.23万"
            },
            {
                "stockId": "79392472154616",
                "marketLabel": "SH",
                "stockCode": "688056",
                "name": "莱伯泰科",
                "price": "46.29",
                "markcap": "31.22亿",
                "changeRatio": "-3.88",
                "change": "-1.87",
                "volume": "767.36万"
            }
        ],
        "total": 15
    }
}
```

