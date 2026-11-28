# 护理清单的保密出纸与格口清场

本机演练资料包括保密打印设备的格口、纸面交接材料、班次和缓存回报。所有对象、凭据、内容和现场回报均为合成数据。

使用 Python 3.11 标准库。启动本地资料交换端时，为每次演练使用独立的临时数据库。终止进程后可用相同数据库继续演练。

```bash
state=$(mktemp -d)
python3 peer.py --db "$state/peer.db"
```

另开终端查看来源及已投递的记录。

```bash
curl -fsS http://127.0.0.1:8765/sources
curl -fsS http://127.0.0.1:8765/events
```

[交换协议](transport.md)说明游标、联调和请求回执。[资料字典](records.md)说明各种资料的承载范围与含义。

用 `python3 -m unittest discover -s tests -v` 检查本地交换协议和资料引用。
