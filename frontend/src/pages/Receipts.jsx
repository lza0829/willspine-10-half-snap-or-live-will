import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Receipts() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const load = async () => setList((await api.receipts(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);
  return (
    <div>
      <h1>收条栏</h1>
      <p className="lead">投递成功后落下的收条。半投收口收条会写明跟的是起抄钉还是现钉，以及当时的自动投递取值。互证屏会拿这里的实测跟会话册投影对。</p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>投递ID</th><th>码</th><th>明细</th><th>跟钉口径</th><th>自动投递取值</th><th>半投ID</th><th>时间</th></tr></thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.id}>
                <td>{r.id}</td><td>{r.delivery_id}</td><td>{r.code}</td>
                <td>{r.detail}</td><td>{r.follow_mode || "-"}</td><td>{r.auto_fire || "-"}</td>
                <td>{r.inflight_id || "-"}</td><td>{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
