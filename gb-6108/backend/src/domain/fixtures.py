FIXTURES = [
    {
        "code": "GT-N1-1124",
        "title": "北一闸掉电页巡检",
        "description": "一次断电后的五个页样本，核查撕裂页、双损页、未落双写区及过期副本。",
        "payload": {
            "pages": [
                {"page": "N1-021", "generation": 8, "event": "torn",
                 "before": "GATE21 07:10 压力 18kPa", "after": "GATE21 07:18 试启通过 22kPa"},
                {"page": "N1-022", "generation": 4, "event": "complete",
                 "before": "GATE22 07:12 开度 4cm", "after": "GATE22 07:20 开度 11cm"},
                {"page": "N1-023", "generation": 6, "event": "both",
                 "before": "GATE23 07:13 待复位", "after": "GATE23 07:21 限位通过"},
                {"page": "N1-024", "generation": 12, "event": "before_shadow",
                 "before": "GATE24 07:14 传感器待检", "after": "GATE24 07:22 传感器复位"},
                {"page": "N1-025", "generation": 3, "event": "stale",
                 "before": "GATE25 07:15 等待复核", "after": "GATE25 07:23 复核已签"},
            ]
        },
    },
    {
        "code": "GT-S2-1124",
        "title": "南二闸同代冲突",
        "description": "数据页和双写页各自校验通过，但同一代包含两条不同的复位说明。",
        "payload": {
            "pages": [
                {"page": "S2-006", "generation": 11, "event": "disagree",
                 "before": "GATE6 08:05 下落正常", "after": "GATE6 08:11 复位正常"},
                {"page": "S2-007", "generation": 5, "event": "before_target",
                 "before": "GATE7 08:07 已关闭", "after": "GATE7 08:15 开度 6cm"},
            ]
        },
    },
    {
        "code": "GT-N1-1125",
        "title": "北一闸启闭整笔对账（首批）",
        "description": "六笔启闭会话共用日志页，按启闭顺序凭证对账：缺页级联隔离，无关会话照常恢复，晚到凭证先隔离。",
        "payload": {
            "sessions": [
                {"session": "KQ-01", "entries": [
                    {"page": "N1-031", "generation": 5, "event": "torn",
                     "before": "GATE31 07:10 待命", "after": "GATE31 07:16 试启通过"},
                ]},
                {"session": "KQ-02", "entries": [
                    {"page": "N1-032", "generation": 3, "event": "complete",
                     "before": "GATE32 07:11 开度 4cm", "after": "GATE32 07:17 开度 9cm"},
                ]},
                {"session": "KQ-03", "entries": [
                    {"page": "N1-032", "generation": 4, "event": "both",
                     "before": "GATE32 07:17 开度 9cm", "after": "GATE32 07:24 开度 14cm"},
                    {"page": "N1-033", "generation": 7, "event": "torn",
                     "before": "GATE33 07:12 压力 16kPa", "after": "GATE33 07:25 压力 21kPa"},
                ]},
                {"session": "KQ-04", "entries": [
                    {"page": "N1-032", "generation": 5, "event": "torn",
                     "before": "GATE32 07:24 开度 14cm", "after": "GATE32 07:31 开度 18cm"},
                ]},
                {"session": "KQ-05", "entries": [
                    {"page": "N1-034", "generation": 2, "event": "torn",
                     "before": "GATE34 07:13 待复位", "after": "GATE34 07:32 限位通过"},
                ]},
                {"session": "KQ-06", "entries": [
                    {"page": "N1-035", "generation": 9, "event": "before_target",
                     "before": "GATE35 07:14 已关闭", "after": "GATE35 07:33 开度 6cm"},
                ]},
            ],
            # KQ-05 的落盘凭证在掉电时未到；其余五笔凭证已确认落盘。
            "vouchers": ["KQ-01", "KQ-02", "KQ-03", "KQ-04", "KQ-06"],
            "late_vouchers": [],
        },
    },
    {
        "code": "GT-N1-1126",
        "title": "北一闸启闭整笔对账（晚到凭证复演）",
        "description": "复演批次补入 KQ-05 的晚到落盘记录；同代页面复原后整笔采用，首批已签核证据保持原样。",
        "payload": {
            "sessions": [
                {"session": "KQ-01", "entries": [
                    {"page": "N1-031", "generation": 5, "event": "torn",
                     "before": "GATE31 07:10 待命", "after": "GATE31 07:16 试启通过"},
                ]},
                {"session": "KQ-02", "entries": [
                    {"page": "N1-032", "generation": 3, "event": "complete",
                     "before": "GATE32 07:11 开度 4cm", "after": "GATE32 07:17 开度 9cm"},
                ]},
                {"session": "KQ-03", "entries": [
                    {"page": "N1-032", "generation": 4, "event": "both",
                     "before": "GATE32 07:17 开度 9cm", "after": "GATE32 07:24 开度 14cm"},
                    {"page": "N1-033", "generation": 7, "event": "torn",
                     "before": "GATE33 07:12 压力 16kPa", "after": "GATE33 07:25 压力 21kPa"},
                ]},
                {"session": "KQ-04", "entries": [
                    {"page": "N1-032", "generation": 5, "event": "torn",
                     "before": "GATE32 07:24 开度 14cm", "after": "GATE32 07:31 开度 18cm"},
                ]},
                {"session": "KQ-05", "entries": [
                    {"page": "N1-034", "generation": 2, "event": "torn",
                     "before": "GATE34 07:13 待复位", "after": "GATE34 07:32 限位通过"},
                ]},
                {"session": "KQ-06", "entries": [
                    {"page": "N1-035", "generation": 9, "event": "before_target",
                     "before": "GATE35 07:14 已关闭", "after": "GATE35 07:33 开度 6cm"},
                ]},
            ],
            "vouchers": ["KQ-01", "KQ-02", "KQ-03", "KQ-04", "KQ-06"],
            # KQ-05 的凭证在复演批次晚到补入。
            "late_vouchers": ["KQ-05"],
        },
    },
]
