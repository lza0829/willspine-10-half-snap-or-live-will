import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Policy() {
  const [did, setDid] = useState(1);
  const [pol, setPol] = useState(null);
  const [ttl, setTtl] = useState(300);
  const [auto, setAuto] = useState("是");
  const [voidR, setVoidR] = useState("否");
  const [freeze, setFreeze] = useState("否");
  const [follow, setFollow] = useState("跟起抄快照");
  const [msg, setMsg] = useState("");
  const load = async () => {
    const p = await api.policy(did);
    setPol(p);
    setTtl(p.ttl_sec);
    setAuto(p.auto_fire);
    setVoidR(p.void_on_reconnect);
    setFreeze(p.freeze);
    setFollow(p.half_follow);
  };
  useEffect(() => { load().catch(console.error); }, [did]);
  const save = async () => {
    setMsg(formatResult(await api.setPolicy(did, {
      TTL秒: ttl, 自动投递: auto, 重连作废: voidR, 冻结: freeze, 半投跟钉: follow,
    })));
    // 保存后立刻旁读，规钉页不得停留在旧值。
    const p = await api.policy(did);
    setPol(p);
    setAuto(p.auto_fire);
    setFollow(p.half_follow);
  };
  return (
    <div>
      <h1>规钉页</h1>
      <p className="lead">遗嘱 TTL、异常是否自动投递、重连是否作废、全局冻结，以及半投收口跟哪一钉。规钉按端独立保存。</p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>TTL秒<input type="number" value={ttl} onChange={(e) => setTtl(+e.target.value || 0)} /></label>
        <label>自动投递
          <select value={auto} onChange={(e) => setAuto(e.target.value)}>
            <option value="是">是</option><option value="否">否</option>
          </select>
        </label>
        <label>重连作废
          <select value={voidR} onChange={(e) => setVoidR(e.target.value)}>
            <option value="否">否</option><option value="是">是</option>
          </select>
        </label>
        <label>冻结
          <select value={freeze} onChange={(e) => setFreeze(e.target.value)}>
            <option value="否">否</option><option value="是">是</option>
          </select>
        </label>
        <label>半投跟钉
          <select value={follow} onChange={(e) => setFollow(e.target.value)}>
            <option value="跟起抄快照">跟起抄快照</option><option value="跟现钉">跟现钉</option>
          </select>
        </label>
        <button onClick={save}>保存</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      {pol && (
        <div className="kpi">
          <div className="cell"><div className="n">{pol.ttl_sec}</div><div className="l">TTL秒</div></div>
          <div className="cell"><div className="n">{pol.auto_fire}</div><div className="l">自动投递（现钉）</div></div>
          <div className="cell"><div className="n">{pol.void_on_reconnect}</div><div className="l">重连作废</div></div>
          <div className="cell"><div className="n">{pol.freeze}</div><div className="l">冻结</div></div>
          <div className="cell"><div className="n" style={{ fontSize: 16 }}>{pol.half_follow}</div><div className="l">半投跟钉</div></div>
        </div>
      )}
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
