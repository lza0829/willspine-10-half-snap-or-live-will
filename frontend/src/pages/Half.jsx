import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Half() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const [sid, setSid] = useState(1);
  const [deliveryId, setDeliveryId] = useState("");
  const [hid, setHid] = useState(1);
  const [msg, setMsg] = useState("");
  const load = async () => setList((await api.half(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);

  const start = async () => {
    const body = { 会话ID: sid, 种类: "投递" };
    if (deliveryId !== "") body.投递ID = +deliveryId;
    const r = await api.halfStart(body);
    setMsg(formatResult(r));
    if (r.id) setHid(r.id);
    await load();
  };
  const recite = async () => {
    setMsg(formatResult(await api.halfRecite({ 半投ID: hid })));
    await load();
  };
  const finish = async (ok) => {
    setMsg(formatResult(await api.halfFinish({ 半投ID: hid, 成功: ok })));
    await load();
  };
  const abandon = async () => {
    setMsg(formatResult(await api.halfAbandon({ 半投ID: hid })));
    await load();
  };
  const row = list.find((h) => h.id === hid);
  return (
    <div>
      <h1>半投途</h1>
      <p className="lead">
        投递半截进行中会钉住起抄时的自动投递取值；收口按规钉页「半投跟钉」听法——跟起抄快照则结果锁死起抄钉，
        跟现钉则结果须与收口前已保存并抄录的现钉一致。起抄钉与现钉分两格抄录，对完才收。
      </p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>会话ID<input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 1)} /></label>
        <label>投递ID<input value={deliveryId} placeholder="留空则取会话待投" onChange={(e) => setDeliveryId(e.target.value.replace(/[^0-9]/g, ""))} /></label>
        <label>半投ID<input type="number" value={hid} onChange={(e) => setHid(+e.target.value || 1)} /></label>
        <button onClick={start}>起半投</button>
        <button onClick={recite}>抄现钉</button>
        <button onClick={() => finish(true)}>收成功</button>
        <button className="secondary" onClick={() => finish(false)}>收失败</button>
        <button className="secondary" onClick={abandon}>放弃半投</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      {row && (
        <div className="kpi">
          <div className="cell"><div className="n">{row.起抄钉 || "-"}</div><div className="l">起抄钉（自动投递）</div></div>
          <div className="cell"><div className="n">{row.现钉 || "-"}</div><div className="l">现钉（自动投递抄录）</div></div>
          <div className="cell"><div className="n" style={{ fontSize: 16 }}>{row.现规钉}</div><div className="l">已存规钉旁读</div></div>
          <div className="cell"><div className="n" style={{ fontSize: 16 }}>{row.跟钉口径}</div><div className="l">半投跟钉</div></div>
        </div>
      )}
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>端</th><th>会话</th><th>目标</th><th>状态</th><th>起抄钉</th><th>现钉</th><th>收口跟谁</th><th>结果取值</th><th>时间</th></tr></thead>
          <tbody>
            {list.map((h) => (
              <tr key={h.id}>
                <td>{h.id}</td><td>{h.device_id}</td><td>{h.session_id}</td>
                <td>{h.target}</td><td>{h.state}</td>
                <td>{h.起抄钉 || "-"}</td><td>{h.现钉 || "-"}</td>
                <td>{h.followed || "-"}</td><td>{h.result_auto || "-"}</td>
                <td>{h.updated_at || h.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
