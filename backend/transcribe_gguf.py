"""Direct Python ctypes bridge to Handy's transcribe.dll (v0.6.0) for Qwen3-ASR 1.7B & Nemotron 3.5 GGUF models."""

from __future__ import annotations

import ctypes
import os
import threading
from types import SimpleNamespace
from typing import Any, Optional

# ABI struct IDs from transcribe.h v0.6.0
_ABI_MODEL_LOAD_PARAMS = 0
_ABI_SESSION_PARAMS = 1
_ABI_RUN_PARAMS = 2
_ABI_DEVICE_INFO = 13

# Enum constants from transcribe.h v0.6.0
_BACKEND_AUTO = 0
_BACKEND_CPU = 1
_BACKEND_VULKAN = 3

_DEVICE_TYPE_GPU = 1
_KV_TYPE_AUTO = 0
_TASK_TRANSCRIBE = 0
_TIMESTAMPS_NONE = 0
_PNC_MODE_ON = 2
_ITN_MODE_DEFAULT = 0
_DIARIZE_MODE_OFF = 1
_TRANSCRIPT_STYLE_CLEAN = 2

_HANDY_APP_DIRS = [
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Handy"),
    r"C:\Program Files\Handy",
]

_HANDY_MODEL_SPECS: list[tuple[str, str, str, list[str]]] = [
    (
        "handy-qwen3-asr-1.7b",
        "Qwen3-ASR 1.7B (Handy GGUF · Best EN+HI)",
        "Qwen3-ASR-1.7B-Q8_0.gguf",
        [
            r"D:\HandyModels\models\Qwen3-ASR-1.7B-Q8_0.gguf",
            os.path.join(os.environ.get("APPDATA", ""), "com.pais.handy", "models", "Qwen3-ASR-1.7B-Q8_0.gguf"),
        ],
    ),
    (
        "handy-nemotron-0.6b",
        "Nemotron 3.5 0.6B (Handy GGUF · Fast)",
        "nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf",
        [
            r"D:\HandyModels\models--handy-computer--nemotron-3.5-asr-streaming-0.6b-gguf\snapshots",
            os.path.expanduser(
                r"~/.cache/huggingface/hub/models--handy-computer--nemotron-3.5-asr-streaming-0.6b-gguf/snapshots"
            ),
        ],
    ),
]


class _DeviceInfo(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint64),
        ("name", ctypes.c_char_p),
        ("description", ctypes.c_char_p),
        ("kind", ctypes.c_char_p),
        ("device_id", ctypes.c_char_p),
        ("memory_total", ctypes.c_uint64),
        ("memory_free", ctypes.c_uint64),
        ("device_type", ctypes.c_int),
        ("device_uuid", ctypes.c_char_p),
    ]


class _ModelLoadParams(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint64),
        ("backend", ctypes.c_int),
        ("device", ctypes.c_void_p),
        ("no_mmap", ctypes.c_bool),
        ("metadata_only", ctypes.c_bool),
    ]


class _SessionParams(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint64),
        ("n_threads", ctypes.c_int),
        ("kv_type", ctypes.c_int),
        ("n_ctx", ctypes.c_int32),
    ]


class _RunParams(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint64),
        ("task", ctypes.c_int),
        ("timestamps", ctypes.c_int),
        ("pnc", ctypes.c_int),
        ("itn", ctypes.c_int),
        ("diarize", ctypes.c_int),
        ("language", ctypes.c_char_p),
        ("target_language", ctypes.c_char_p),
        ("keep_special_tags", ctypes.c_bool),
        ("family", ctypes.c_void_p),
        ("spec_k_drafts", ctypes.c_int32),
        ("vocabulary", ctypes.POINTER(ctypes.c_char_p)),
        ("n_vocabulary", ctypes.c_int32),
        ("prompt", ctypes.c_char_p),
        ("prefix", ctypes.c_char_p),
        ("transcript_style", ctypes.c_int),
    ]


def find_handy_dll_dir() -> Optional[str]:
    for d in _HANDY_APP_DIRS:
        if d and os.path.isfile(os.path.join(d, "transcribe.dll")):
            return d
    return None


def _resolve_model_file(filename: str, roots: list[str]) -> Optional[str]:
    for r in roots:
        if not r:
            continue
        if os.path.isfile(r):
            return r
        if os.path.isdir(r):
            direct = os.path.join(r, filename)
            if os.path.isfile(direct):
                return direct
            for root_dir, _, files in os.walk(r):
                if filename in files:
                    cand = os.path.join(root_dir, filename)
                    if os.path.isfile(cand):
                        return cand
    return None


def list_handy_gguf_models() -> list[dict[str, Any]]:
    """Discover Handy's local GGUF ASR models (D:\\HandyModels or AppData/HF junctions)."""
    dll_available = find_handy_dll_dir() is not None
    out: list[dict[str, Any]] = []
    for model_id, label, filename, roots in _HANDY_MODEL_SPECS:
        path = _resolve_model_file(filename, roots)
        size_mb = 0
        if path:
            try:
                size_mb = int(round(os.path.getsize(path) / (1024 * 1024)))
            except OSError:
                size_mb = 0
        out.append(
            {
                "id": model_id,
                "label": label,
                "cached": bool(dll_available and path and size_mb > 100),
                "path": path or "",
                "size_mb": size_mb,
                "runtime": "handy_gguf",
            }
        )
    return out


_RUNTIME_LOCK = threading.Lock()
_LIB: Optional[ctypes.CDLL] = None
_LIB_DIR: Optional[str] = None
_DEVICES_READY = False


def _load_library() -> tuple[ctypes.CDLL, str]:
    global _LIB, _LIB_DIR, _DEVICES_READY
    with _RUNTIME_LOCK:
        if _LIB is not None and _LIB_DIR is not None:
            return _LIB, _LIB_DIR
        dll_dir = find_handy_dll_dir()
        if not dll_dir:
            raise FileNotFoundError("Handy transcribe.dll not found.")
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(dll_dir)
            except OSError:
                pass
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        if dll_dir not in path_entries:
            os.environ["PATH"] = os.pathsep.join([dll_dir, *path_entries])

        lib = ctypes.CDLL(os.path.join(dll_dir, "transcribe.dll"))
        lib.transcribe_abi_struct_size.argtypes = [ctypes.c_int]
        lib.transcribe_abi_struct_size.restype = ctypes.c_size_t
        for abi_id, py_cls in (
            (_ABI_MODEL_LOAD_PARAMS, _ModelLoadParams),
            (_ABI_SESSION_PARAMS, _SessionParams),
            (_ABI_RUN_PARAMS, _RunParams),
            (_ABI_DEVICE_INFO, _DeviceInfo),
        ):
            expected = lib.transcribe_abi_struct_size(abi_id)
            actual = ctypes.sizeof(py_cls)
            if expected != actual:
                raise RuntimeError(f"transcribe.dll ABI mismatch for struct id={abi_id}: dll={expected} py={actual}")

        lib.transcribe_init_backends.argtypes = [ctypes.c_char_p]
        lib.transcribe_init_backends.restype = ctypes.c_int
        lib.transcribe_device_count.restype = ctypes.c_int
        lib.transcribe_device_get.argtypes = [ctypes.c_int]
        lib.transcribe_device_get.restype = ctypes.c_void_p
        lib.transcribe_device_info_init.argtypes = [ctypes.POINTER(_DeviceInfo)]
        lib.transcribe_device_get_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DeviceInfo)]
        lib.transcribe_device_get_info.restype = ctypes.c_int
        lib.transcribe_model_load_params_init.argtypes = [ctypes.POINTER(_ModelLoadParams)]
        lib.transcribe_model_load_file.argtypes = [
            ctypes.c_char_p,
            ctypes.POINTER(_ModelLoadParams),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        lib.transcribe_model_load_file.restype = ctypes.c_int
        lib.transcribe_model_free.argtypes = [ctypes.c_void_p]
        lib.transcribe_model_backend.argtypes = [ctypes.c_void_p]
        lib.transcribe_model_backend.restype = ctypes.c_char_p
        lib.transcribe_session_params_init.argtypes = [ctypes.POINTER(_SessionParams)]
        lib.transcribe_session_init.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_SessionParams),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        lib.transcribe_session_init.restype = ctypes.c_int
        lib.transcribe_session_free.argtypes = [ctypes.c_void_p]
        lib.transcribe_run_params_init.argtypes = [ctypes.POINTER(_RunParams)]
        lib.transcribe_run.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            ctypes.POINTER(_RunParams),
        ]
        lib.transcribe_run.restype = ctypes.c_int
        lib.transcribe_full_text.argtypes = [ctypes.c_void_p]
        lib.transcribe_full_text.restype = ctypes.c_char_p
        lib.transcribe_detected_language.argtypes = [ctypes.c_void_p]
        lib.transcribe_detected_language.restype = ctypes.c_char_p
        lib.transcribe_status_string.argtypes = [ctypes.c_int]
        lib.transcribe_status_string.restype = ctypes.c_char_p

        if not _DEVICES_READY:
            rc = lib.transcribe_init_backends(dll_dir.encode("utf-8"))
            if rc != 0:
                raise RuntimeError(f"transcribe_init_backends failed rc={rc}")
            _DEVICES_READY = True

        _LIB = lib
        _LIB_DIR = dll_dir
        return lib, dll_dir


def _pick_best_device(lib: ctypes.CDLL) -> tuple[Optional[ctypes.c_void_p], str, int]:
    """Select discrete NVIDIA/AMD GPU (Vulkan) first, then integrated GPU, else CPU."""
    count = int(lib.transcribe_device_count())
    best_gpu = None
    best_gpu_desc = ""
    best_igpu = None
    best_igpu_desc = ""
    for i in range(count):
        dev = lib.transcribe_device_get(i)
        if not dev:
            continue
        info = _DeviceInfo()
        lib.transcribe_device_info_init(ctypes.byref(info))
        if lib.transcribe_device_get_info(dev, ctypes.byref(info)) != 0:
            continue
        name = (info.name or b"").decode("utf-8", "ignore")
        desc = (info.description or b"").decode("utf-8", "ignore")
        label = f"{name}:{desc}" if desc else name
        if info.device_type == _DEVICE_TYPE_GPU and ("nvidia" in desc.lower() or best_gpu is None):
            best_gpu = dev
            best_gpu_desc = label
        elif info.device_type == 2 and best_igpu is None:
            best_igpu = dev
            best_igpu_desc = label
    if best_gpu is not None:
        return best_gpu, best_gpu_desc, _BACKEND_VULKAN
    if best_igpu is not None:
        return best_igpu, best_igpu_desc, _BACKEND_VULKAN
    return None, "CPU", _BACKEND_CPU


class HandyGGUFModel:
    """Thread-safe wrapper exposing Handy's Qwen3-ASR 1.7B / Nemotron 3.5 GGUF models with Whisper-like .transcribe()."""

    def __init__(self, model_id: str, prefer_gpu: bool = True) -> None:
        models = {m["id"]: m for m in list_handy_gguf_models()}
        if model_id not in models or not models[model_id]["cached"]:
            raise FileNotFoundError(f"Handy GGUF model not available: {model_id}")
        self.model_id = model_id
        self.model_path = models[model_id]["path"]
        self._lib, _ = _load_library()
        self._lock = threading.Lock()
        self._model = ctypes.c_void_p()
        self._session = ctypes.c_void_p()

        load_params = _ModelLoadParams()
        self._lib.transcribe_model_load_params_init(ctypes.byref(load_params))
        if prefer_gpu:
            dev, dev_desc, backend_req = _pick_best_device(self._lib)
            load_params.backend = backend_req
            load_params.device = dev
            self.device_label = dev_desc
        else:
            load_params.backend = _BACKEND_CPU
            load_params.device = None
            self.device_label = "CPU"

        rc = self._lib.transcribe_model_load_file(
            self.model_path.encode("utf-8"),
            ctypes.byref(load_params),
            ctypes.byref(self._model),
        )
        if rc != 0 and prefer_gpu:
            # Automatic CPU fallback if Vulkan VRAM is full (e.g. Ollama 7B loaded)
            load_params.backend = _BACKEND_CPU
            load_params.device = None
            self.device_label = "CPU (Vulkan fallback)"
            rc = self._lib.transcribe_model_load_file(
                self.model_path.encode("utf-8"),
                ctypes.byref(load_params),
                ctypes.byref(self._model),
            )
        if rc != 0 or not self._model.value:
            msg = (self._lib.transcribe_status_string(rc) or b"error").decode("utf-8", "ignore")
            raise RuntimeError(f"Failed to load {model_id}: rc={rc} ({msg})")

        sess_params = _SessionParams()
        self._lib.transcribe_session_params_init(ctypes.byref(sess_params))
        sess_params.n_threads = max(2, min(8, (os.cpu_count() or 4) // 2))
        sess_params.kv_type = _KV_TYPE_AUTO
        rc_s = self._lib.transcribe_session_init(self._model, ctypes.byref(sess_params), ctypes.byref(self._session))
        if rc_s != 0 or not self._session.value:
            self._lib.transcribe_model_free(self._model)
            self._model = ctypes.c_void_p()
            msg = (self._lib.transcribe_status_string(rc_s) or b"error").decode("utf-8", "ignore")
            raise RuntimeError(f"Failed to create session for {model_id}: rc={rc_s} ({msg})")

        backend_raw = self._lib.transcribe_model_backend(self._model)
        self.backend_name = (backend_raw or b"vulkan").decode("utf-8", "ignore")

    def transcribe(
        self,
        audio: Any,
        language: Optional[str] = None,
        initial_prompt: Optional[str] = None,
        hotwords: Optional[str] = None,
        **_: Any,
    ) -> tuple[list[Any], Any]:
        import numpy as np

        pcm = np.ascontiguousarray(np.asarray(audio, dtype=np.float32).reshape(-1))
        if len(pcm) == 0:
            return [], SimpleNamespace(language=language or "")

        with self._lock:
            if not self._session.value:
                raise RuntimeError("HandyGGUFModel session closed")
            rp = _RunParams()
            self._lib.transcribe_run_params_init(ctypes.byref(rp))
            rp.task = _TASK_TRANSCRIBE
            rp.timestamps = _TIMESTAMPS_NONE
            rp.pnc = 0  # DEFAULT (avoids warnings on models without explicit pnc toggle)
            rp.itn = _ITN_MODE_DEFAULT
            rp.diarize = 0  # DEFAULT
            rp.transcript_style = 0  # DEFAULT

            lang_bytes = None
            if language and language != "auto":
                lang_bytes = language.encode("utf-8")
                rp.language = lang_bytes

            # Pass context prompt & vocabulary terms (each model uses whichever it supports)
            prompt_bytes = initial_prompt.encode("utf-8") if initial_prompt else None
            if prompt_bytes and "qwen3" in self.model_id:
                rp.prompt = prompt_bytes

            vocab_arr = None
            if hotwords and "nemotron" in self.model_id:
                terms = [t.strip().encode("utf-8") for t in hotwords.split(",") if t.strip()][:24]
                if terms:
                    vocab_arr = (ctypes.c_char_p * len(terms))(*terms)
                    rp.vocabulary = vocab_arr
                    rp.n_vocabulary = len(terms)

            pcm_ptr = pcm.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            rc = self._lib.transcribe_run(self._session, pcm_ptr, len(pcm), ctypes.byref(rp))
            if rc != 0:
                msg = (self._lib.transcribe_status_string(rc) or b"error").decode("utf-8", "ignore")
                raise RuntimeError(f"transcribe_run failed ({self.model_id}): rc={rc} ({msg})")

            full_raw = self._lib.transcribe_full_text(self._session)
            det_raw = self._lib.transcribe_detected_language(self._session)
            text = (full_raw or b"").decode("utf-8", "ignore").strip()
            det_lang = (det_raw or b"").decode("utf-8", "ignore").strip()

        segs = [SimpleNamespace(text=text)] if text else []
        info = SimpleNamespace(language=det_lang or (language or ""))
        return segs, info

    def close(self) -> None:
        with self._lock:
            if self._session.value:
                self._lib.transcribe_session_free(self._session)
                self._session = ctypes.c_void_p()
            if self._model.value:
                self._lib.transcribe_model_free(self._model)
                self._model = ctypes.c_void_p()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
