import { useEffect, useState } from "react";
import { CamIcon, GridIcon, PauseIcon, PlayIcon } from "../icons.jsx";

function addSec(hms, s) {
  const [h, m, x] = hms.split(":").map(Number);
  const tot = h * 3600 + m * 60 + x + Math.round(s);
  return [Math.floor(tot / 3600), Math.floor((tot % 3600) / 60), tot % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

export default function Evidence({ c }) {
  const [view, setView] = useState("video");
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);

  // 사건이 바뀌면 재생 위치를 처음으로
  useEffect(() => { setT(0); setPlaying(false); }, [c.id]);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => setT((p) => Math.min(c.dur, p + 0.25)), 250);
    return () => clearInterval(id);
  }, [playing, c.dur]);

  useEffect(() => { if (playing && t >= c.dur) setPlaying(false); }, [playing, t, c.dur]);

  const togglePlay = () => {
    if (!playing && t >= c.dur) setT(0);
    setPlaying(!playing);
  };

  const seek = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    setT(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * c.dur);
  };

  const p = (t / c.dur) * 100;

  return (
    <section className="panel">
      <div className="vhead">
        <i className="rec"></i>
        <h2>{c.cam} 녹화 영상</h2>
        <span className="range mono">{c.range[0]} ~ {c.range[1]}</span>
        <div className="seg" role="group" aria-label="보기 전환">
          <button type="button" aria-pressed={view === "video"} onClick={() => setView("video")}><PlayIcon />영상 재생</button>
          <button type="button" aria-pressed={view === "frames"} onClick={() => setView("frames")}><GridIcon strokeWidth={2.2} />근거 프레임 보기</button>
        </div>
      </div>

      <div hidden={view !== "video"}>
        <div className="stage">
          {c.img ? (
            <>
              <img src={c.img} alt={`${c.cam} 녹화 화면`} />
              {c.flag && <span className="flag">⚠ {c.flag}</span>}
            </>
          ) : (
            <div className="noimg">
              <div className="osd">{c.range[0]} (KST)<br />{c.camId} <em>[REC]</em><br />SEOUL/GS25-089</div>
              <div className="c"><CamIcon />데모 데이터: 이 사건의 영상 미리보기는 없습니다</div>
            </div>
          )}
        </div>
        <div className="controls">
          <button className="play" type="button" aria-label={playing ? "일시정지" : "재생"} onClick={togglePlay}>
            {playing ? <PauseIcon /> : <PlayIcon />}
          </button>
          <span className="tc">{addSec(c.range[0], t)} <span>/ {c.range[1]}</span></span>
          <div className="track" onClick={seek}>
            <div className="sus" style={{ left: `${(c.sus[0] / c.dur) * 100}%`, width: `${((c.sus[1] - c.sus[0]) / c.dur) * 100}%` }}></div>
            <div className="prog" style={{ width: `${p}%` }}></div>
            <div className="head" style={{ left: `${p}%` }}></div>
          </div>
          <span className="speed">배속 1.0x</span>
        </div>
      </div>

      <div hidden={view !== "frames"}>
        <div className="frames-note"><span>사건 진행 단계별 핵심 근거 장면</span><span>클릭 시 해당 구간으로 이동</span></div>
        <div className="frames">
          {c.frames.map((f) => (
            <button
              key={f.st}
              className={`frame ${f.key ? "key" : ""}`}
              type="button"
              onClick={() => { setT(f.at); setPlaying(false); setView("video"); }}
            >
              <div className="th">
                {f.img ? <img src={f.img} alt="" /> : <div className="noimg"></div>}
                <span className="st">{f.st}</span><span className="ts">{f.ts}</span>
              </div>
              <div className="cap"><b>{f.t}</b>{f.d && <span>{f.d}</span>}</div>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
