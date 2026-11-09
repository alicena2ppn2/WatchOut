import { useEffect, useRef, useState } from "react";
import { CamIcon, PauseIcon, PlayIcon } from "../icons.jsx";

function addSec(hms, s) {
  const [h, m, x] = hms.split(":").map(Number);
  const tot = h * 3600 + m * 60 + x + Math.round(s);
  return [Math.floor(tot / 3600), Math.floor((tot % 3600) / 60), tot % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

const hideOnError = (e) => { e.currentTarget.style.display = "none"; };

// c.offset: 재생바 0초에 해당하는 원본 영상 시점(초). 데모 데이터는 0
export default function Evidence({ c }) {
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [videoOk, setVideoOk] = useState(true);
  const [imgOk, setImgOk] = useState(true);
  const video = useRef(null);
  const offset = c.offset ?? 0;
  const hasVideo = Boolean(c.videoUrl) && videoOk;

  // 사건이 바뀌면 재생 위치를 처음으로
  useEffect(() => { setT(0); setPlaying(false); setVideoOk(true); setImgOk(true); }, [c.id]);

  // 영상이 없을 때는 타이머로 재생바만 움직인다
  useEffect(() => {
    if (!playing || hasVideo) return;
    const id = setInterval(() => setT((p) => Math.min(c.dur, p + 0.25)), 250);
    return () => clearInterval(id);
  }, [playing, hasVideo, c.dur]);

  useEffect(() => { if (playing && !hasVideo && t >= c.dur) setPlaying(false); }, [playing, hasVideo, t, c.dur]);

  const seekTo = (sec) => {
    const s = Math.max(0, Math.min(c.dur, sec));
    setT(s);
    if (hasVideo && video.current) video.current.currentTime = offset + s;
  };

  const togglePlay = () => {
    const restart = !playing && t >= c.dur;
    if (restart) seekTo(0);
    if (hasVideo && video.current) {
      if (playing) video.current.pause();
      else video.current.play().catch(() => setPlaying(false));
    }
    setPlaying(!playing);
  };

  const onTimeUpdate = () => {
    const s = video.current.currentTime - offset;
    setT(Math.max(0, Math.min(c.dur, s)));
    if (s >= c.dur) { video.current.pause(); setPlaying(false); }
  };

  const seek = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    seekTo(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * c.dur);
  };

  const p = (t / c.dur) * 100;

  return (
    <section className="evidence">
      <div className="vhead">
        <div>
          <h2>{c.title}{c.isMock && <span className="demo-tag">데모 결과</span>}</h2>
          <span className="sub"><i className="rec"></i>{c.cam} · {c.range[0]} ~ {c.range[1]}</span>
        </div>
      </div>

      <div className="stage">
        {hasVideo ? (
          <video
            key={c.id}
            ref={video}
            src={c.videoUrl}
            muted
            playsInline
            preload="metadata"
            onLoadedMetadata={() => { video.current.currentTime = offset + t; }}
            onTimeUpdate={onTimeUpdate}
            onError={() => { setVideoOk(false); setPlaying(false); }}
          />
        ) : c.img && imgOk ? (
          <>
            <img src={c.img} alt={`${c.cam} 녹화 화면`} onError={() => setImgOk(false)} />
            {c.flag && <span className="flag">{c.flag}</span>}
          </>
        ) : (
          <div className="noimg">
            <div className="osd">{c.range[0]} ({c.clockNote ?? "KST"})<br />{c.camId} <em>[REC]</em></div>
            <div className="c"><CamIcon />이 사건의 영상 미리보기는 없습니다</div>
          </div>
        )}
        {hasVideo && c.flag && <span className="flag">{c.flag}</span>}
        <div className="controls">
          <button className="play" type="button" aria-label={playing ? "일시정지" : "재생"} onClick={togglePlay}>
            {playing ? <PauseIcon /> : <PlayIcon />}
          </button>
          <div className="track" onClick={seek}>
            <div className="sus" style={{ left: `${(c.sus[0] / c.dur) * 100}%`, width: `${((c.sus[1] - c.sus[0]) / c.dur) * 100}%` }}></div>
            <div className="prog" style={{ width: `${p}%` }}></div>
            <div className="head" style={{ left: `${p}%` }}></div>
          </div>
          <span className="tc">{addSec(c.range[0], t)}</span>
        </div>
      </div>

      <div className="frames">
        {c.frames.length === 0 && <div className="empty">근거 프레임이 없습니다.</div>}
        {c.frames.map((f, i) => (
          <button
            key={f.id ?? f.st}
            className={`frame${f.key ? " key" : ""}`}
            type="button"
            title="클릭하면 해당 장면으로 이동합니다"
            onClick={() => { video.current?.pause(); setPlaying(false); seekTo(f.at); }}
          >
            <div className="th">
              {f.img ? <img src={f.img} alt="" onError={hideOnError} /> : <div className="noimg"></div>}
              <span className="st">{String(i + 1).padStart(2, "0")} · {f.st.replace(/^\d단계:\s*/, "")}</span>
              <span className="ts">{f.ts}</span>
            </div>
            <div className="cap"><b>{f.t}</b>{f.d && <span>{f.d}</span>}</div>
          </button>
        ))}
      </div>
    </section>
  );
}
