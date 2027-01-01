"""Speaker verification: Jarvis knows who is talking.

The owner (管理员) enrols first; afterwards only the admin can add somebody else ("录入声纹" → name → read six
lines), and each person gets their own voiceprint. Every wake and command is matched against all enrolled voices:
the best match above its own threshold wins, so Jarvis can tell family members apart instead of ignoring them.
A voice that matches nobody (a video, music, a stranger, Jarvis's own echo) is ignored.

Each line becomes a 192-number voiceprint from a CAM++ model (3D-Speaker, Chinese + English, run by sherpa-onnx).

  ~/.jarvis/models/speaker/<model>.onnx   the model
  ~/.jarvis/voiceprint.json               users: {id: {name, admin, mean, each, self, threshold}}, owner, recent

Every decision is logged ("voiceprint: 妈妈 0.71 / 0.42 -> yes, command") so the thresholds can be tuned from real use.
"""
import json
import os
import threading
import time
import uuid
from pathlib import Path

import numpy as np

from .paths import DATA, MODELS

_NAME = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
MODEL = Path(os.environ.get("JARVIS_SPEAKER_MODEL", MODELS / "speaker" / _NAME))
if not MODEL.exists() and (DATA / "models" / "speaker" / _NAME).exists():
    MODEL = DATA / "models" / "speaker" / _NAME          # where 0.x versions kept it
PROFILE = DATA / "voiceprint.json"
SR = 16000
MIN_SECONDS = 0.8          # shorter than this, a voiceprint is not reliable: undecided
LINES = [                  # what a person reads at enrolment: both languages, varied sounds
    "嘿贾维斯，帮我看看今天有什么安排。",
    "Hey Jarvis, what's the weather like tomorrow morning?",
    "把客厅的灯打开，再把空调调到二十六度。",
    "Jarvis, take the Raptor engine apart and show me how it works.",
    "我刚才说的那件事，你帮我记一下，明天提醒我。",
    "Thanks Jarvis, that's all for now.",
]


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class Voiceprint:
    def __init__(self):
        self.ex, self.lock = None, threading.Lock()
        self.profile = None
        self.enrolling, self.enrolled = False, []
        self.pending_name = ""
        self.on = True
        self.last = None                  # the last accepted speaker: {id, name, admin, score}
        self.load()

    # -- model -----------------------------------------------------------------------------------------------------
    def available(self):
        return MODEL.exists()

    def _extractor(self):
        if self.ex is None:
            import sherpa_onnx
            cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=1, provider="cpu")
            self.ex = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        return self.ex

    def embed(self, samples):
        samples = np.asarray(samples, dtype=np.float32)
        if len(samples) < MIN_SECONDS * SR or not self.available():
            return None
        with self.lock:
            ex = self._extractor()
            st = ex.create_stream()
            st.accept_waveform(sample_rate=SR, waveform=samples)
            st.input_finished()
            if not ex.is_ready(st):
                return None
            v = np.asarray(ex.compute(st), dtype=np.float32)
        n = float(np.linalg.norm(v))
        return v / n if n > 0 else None

    # -- the enrolled voices -----------------------------------------------------------------------------------------
    def load(self):
        try:
            p = json.loads(PROFILE.read_text())
        except Exception:
            self.profile = None
            return
        # one old single-voice profile -> the owner's voiceprint
        if "mean" in p and "users" not in p:
            old = {"name": "主人", "admin": True, "created": p.get("created", ""), "mean": p.get("mean"),
                   "each": p.get("each", []), "self": p.get("self", []),
                   "threshold": min(float(p.get("threshold", 0.4)), 0.55)}
            p = {"model": p.get("model", MODEL.name), "created": p.get("created", ""), "on": p.get("on", True),
                 "owner": "owner", "users": {"owner": old}, "recent": p.get("recent", [])}
        users = p.get("users") or {}
        for u in users.values():
            try:
                u["mean"] = np.asarray(u["mean"], np.float32)
                u["each"] = [np.asarray(e, np.float32) for e in u.get("each", [])]
            except Exception:
                pass
        p["users"] = users
        self.profile = p
        self.on = p.get("on", True)

    def save(self):
        if not self.profile:
            return
        p = dict(self.profile)
        us = {}
        for uid, u in p.get("users", {}).items():
            us[uid] = {**{k: v for k, v in u.items() if k not in ("mean", "each")},
                       "mean": [round(float(x), 6) for x in u["mean"]],
                       "each": [[round(float(x), 6) for x in e] for e in u.get("each", [])]}
        p["users"] = us
        p["on"] = self.on
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
        PROFILE.write_text(json.dumps(p, ensure_ascii=False))

    def ready(self):
        return bool(self.profile and self.profile.get("users")) and self.on and self.available()

    def users(self):
        return (self.profile or {}).get("users", {}) if self.profile else {}

    def score(self, v, u):
        """Similarity to one person: the better of the average voiceprint and the closest single line."""
        best = float(np.dot(v, u["mean"]))
        for e in u.get("each", []):
            best = max(best, float(np.dot(v, e)))
        return best

    # -- who is talking ----------------------------------------------------------------------------------------------
    def identify(self, samples, why=""):
        """-> {decided, ok, id, name, admin, score} | None (nothing enrolled) ; decided=False if the clip is too short."""
        if not self.ready():
            return None
        t0 = time.time()
        v = self.embed(samples)
        if v is None:
            log(f"voiceprint: too short ({len(samples) / SR:.1f}s) -> undecided, {why}")
            return {"decided": False}
        best_id, best_s = None, -1.0
        us = self.users()
        for uid, u in us.items():
            s = self.score(v, u)
            if s > best_s:
                best_id, best_s = uid, s
        u = us.get(best_id, {})
        th = float(u.get("threshold", 0.4))
        ok = best_s >= th
        log(f"voiceprint: {u.get('name', best_id)} {best_s:.2f} / {th:.2f} -> {'yes' if ok else 'NO'}, {why} "
            f"({(time.time() - t0) * 1000:.0f} ms)")
        self._remember(best_s, ok, why, best_id)
        self.last = ({"id": best_id, "name": u.get("name", ""), "admin": bool(u.get("admin")), "score": round(best_s, 3)}
                     if ok else None)
        return {"decided": True, "ok": ok, "id": best_id, "name": u.get("name", ""),
                "admin": bool(u.get("admin")), "score": round(best_s, 3), "threshold": th}

    def verify(self, samples, why=""):
        """True: an enrolled person. False: someone or something else. None: can't tell (too short, or nothing enrolled)."""
        r = self.identify(samples, why)
        if not r or not r.get("decided"):
            return None
        return bool(r["ok"])

    def _remember(self, s, ok, why, uid=None):
        """Keep recent scores, so the thresholds can be checked against real use."""
        rec = (self.profile or {}).setdefault("recent", [])
        rec.append([round(time.time()), round(s, 3), int(ok), (why or "")[:20], uid or ""])
        del rec[:-200]
        if len(rec) % 10 == 0:
            try:
                self.save()
            except Exception:
                pass

    def allowed_to_enroll(self):
        """Only the admin may start an enrolment; before the very first one, anybody may."""
        if not self.users():
            return True
        return bool(self.last and self.last.get("admin"))

    # -- enrolment -----------------------------------------------------------------------------------------------------
    def start_enroll(self, name="", admin=False):
        if not self.available():
            return {"ok": False, "error": "the speaker model is missing"}
        self.enrolling, self.enrolled, self.pending_name = True, [], (name or "").strip()
        self._admin_new = bool(admin)
        return {"ok": True, "lines": LINES, "name": self.pending_name}

    def add(self, samples):
        """One line read during enrolment. Returns progress, or the finished voiceprint."""
        if len(samples) < 1.2 * SR:
            return {"ok": False, "short": True, "got": len(self.enrolled), "need": len(LINES)}
        v = self.embed(samples)
        if v is None:
            return {"ok": False, "got": len(self.enrolled), "need": len(LINES)}
        self.enrolled.append(v)
        if len(self.enrolled) < len(LINES):
            return {"ok": True, "got": len(self.enrolled), "need": len(LINES)}
        return self.finish()

    def finish(self):
        self.enrolling = False
        each = self.enrolled
        if len(each) < 3:
            return {"ok": False, "error": "too few lines were heard"}
        mean = np.mean(each, axis=0)
        mean /= np.linalg.norm(mean)
        self_scores = []
        for e in each:
            rest = np.sum(each, axis=0) - e
            n = np.linalg.norm(rest)
            self_scores.append(float(np.dot(e, rest / n)) if n > 0 else 0.0)
        lo = min(self_scores)
        threshold = float(np.clip(lo - 0.12, 0.30, 0.55))
        name = self.pending_name or f"家人{len(self.users()) + 1}"
        admin = bool(getattr(self, "_admin_new", False)) or not self.users()
        uid = "owner" if admin else "u_" + uuid.uuid4().hex[:8]
        if not self.profile:
            self.profile = {"model": MODEL.name, "created": time.strftime("%Y-%m-%d"), "on": True,
                            "owner": uid, "users": {}, "recent": []}
        self.profile.setdefault("users", {})[uid] = {
            "name": name, "admin": admin, "created": time.strftime("%Y-%m-%d %H:%M"),
            "mean": mean, "each": each, "self": [round(x, 3) for x in self_scores],
            "threshold": round(threshold, 3),
        }
        if admin:
            self.profile["owner"] = uid
        self.profile["created"] = time.strftime("%Y-%m-%d")
        self.on = True
        self.save()
        log(f"voiceprint enrolled: {name} ({uid}, admin={admin}) self-similarity {min(self_scores):.2f}.."
            f"{max(self_scores):.2f}, threshold {threshold:.2f}")
        self.last = {"id": uid, "name": name, "admin": admin, "score": 1.0}
        return {"ok": True, "done": True, "id": uid, "name": name, "admin": admin,
                "threshold": round(threshold, 2), "self": self.profile["users"][uid]["self"]}

    def cancel(self):
        self.enrolling, self.enrolled, self.pending_name = False, [], ""

    # -- what the voice layer can do ---------------------------------------------------------------------------------
    def status(self):
        if not self.available():
            return {"ok": True, "state": "no model"}
        us = self.users()
        if not us:
            return {"ok": True, "state": "not enrolled", "note": "Jarvis answers any voice until the owner enrols"}
        rec = (self.profile or {}).get("recent", [])[-50:]
        return {"ok": True, "state": "on" if self.on else "off",
                "users": [{"id": uid, "name": u.get("name"), "admin": bool(u.get("admin")),
                           "threshold": u.get("threshold"), "created": u.get("created")} for uid, u in us.items()],
                "recent_accepted": sum(r[2] for r in rec), "recent_rejected": len(rec) - sum(r[2] for r in rec),
                "last_speaker": self.last}


VP = Voiceprint()
ENROLL = None          # set by the service: ENROLL(name) starts enrolment once Jarvis has finished speaking


def tool():
    return {"type": "function", "function": {
        "name": "voiceprint",
        "description": "Jarvis's speaker verification (声纹): the owner is 管理员 and only the admin may add others. "
                       "Actions: enroll (name = who is about to read: the admin asks first, then this starts reading six "
                       "lines), status (who is enrolled), on / off, forget (name or 'all').",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["enroll", "status", "on", "off", "forget"]},
            "name": {"type": "string", "description": "who to enrol or forget"},
            "loose": {"type": "boolean", "description": "with 'on': a looser threshold, if it keeps ignoring a person"}},
            "required": ["action"]}}}


def run(action="status", loose=False, name="", **_):
    if action == "enroll":
        if not VP.available():
            return {"ok": False, "error": "the speaker model is not installed"}
        if not VP.allowed_to_enroll():
            return {"ok": False, "error": "只有管理员才能录入声纹"}
        nm = (name or "").strip()
        if not nm:
            return {"ok": False, "error": "要录入谁的声纹？让管理员先说名字，例如「录入妈妈的声纹」"}
        if ENROLL:
            ENROLL(nm)
        return {"ok": True, "note": f"Enrolment for {nm} starts as soon as this reply ends: six lines appear for them to "
                                    f"read aloud. Tell the user that in one short sentence."}
    if action == "status":
        return VP.status()
    if action in ("on", "off"):
        if not VP.users():
            return {"ok": False, "error": "no voiceprint yet; enrol first"}
        VP.on = action == "on"
        if action == "on" and loose:
            for u in VP.users().values():
                u["threshold"] = round(max(0.25, float(u.get("threshold", 0.4)) - 0.06), 3)
        VP.save()
        return VP.status()
    if action == "forget":
        nm = (name or "").strip().lower()
        if not VP.users():
            return {"ok": True, "note": "nothing enrolled"}
        if nm in ("all", "全部"):
            try:
                PROFILE.unlink()
            except Exception:
                pass
            VP.profile = None
            VP.last = None
            return {"ok": True, "note": "声纹全部删除，Jarvis 会响应任何人"}
        gone = [uid for uid, u in VP.users().items() if nm and nm in (u.get("name") or "").lower()]
        for uid in gone:
            VP.users().pop(uid, None)
        VP.save()
        return {"ok": bool(gone), "forgot": gone, "note": "已删除" if gone else "没找到这个名字"}
    return {"ok": False, "error": "unknown action"}


def provide():
    return [(tool(), run)], ""
