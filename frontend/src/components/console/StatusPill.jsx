import { STATUS } from "../../data/cases.js";

export default function StatusPill({ status }) {
  const s = STATUS[status];
  return <span className={`pill ${s.c}`}>{s.l}</span>;
}
