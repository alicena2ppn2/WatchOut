import { STATUS } from "../../data/cases.js";

export default function StatusPill({ status }) {
  const s = STATUS[status];
  return <span className={`pill ${s.o ? "o" : ""} ${s.c}`}><i></i>{s.l}</span>;
}
