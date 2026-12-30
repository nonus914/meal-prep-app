import { useEffect, useRef, useState } from "react";
import { Mic, Square, Loader2 } from "lucide-react";

const MAX_DURATION_SEC = 45;

const CANDIDATE_MIME_TYPES = [
  { mime: "audio/webm;codecs=opus", ext: "webm" },
  { mime: "audio/webm", ext: "webm" },
  { mime: "audio/mp4", ext: "mp4" },
  { mime: "audio/ogg;codecs=opus", ext: "ogg" },
  { mime: "audio/ogg", ext: "ogg" },
];

function pickSupportedRecorderFormat() {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return { mime: "", ext: "webm" };
  }
  for (const candidate of CANDIDATE_MIME_TYPES) {
    if (MediaRecorder.isTypeSupported(candidate.mime)) {
      return candidate;
    }
  }
  return { mime: "", ext: "webm" };
}

function formatTimer(seconds) {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export default function VoiceNoteButton({
  label = "Dicter",
  onAudioReady,
  disabled = false,
}) {
  const [status, setStatus] = useState("idle"); // "idle" | "recording" | "analyzing"
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState("");

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const formatRef = useRef({ mime: "", ext: "webm" });
  const unmountedRef = useRef(false);

  const cleanupResources = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    recorderRef.current = null;
  };

  useEffect(() => {
    unmountedRef.current = false;
    return () => {
      unmountedRef.current = true;
      if (recorderRef.current && recorderRef.current.state === "recording") {
        try {
          recorderRef.current.stop();
        } catch {
          // ignore
        }
      }
      cleanupResources();
    };
  }, []);

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state === "recording") {
      recorderRef.current.stop();
    }
  };

  const startRecording = async () => {
    setError("");

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError("La dictée vocale n'est pas prise en charge par ce navigateur.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (unmountedRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }

      streamRef.current = stream;
      chunksRef.current = [];
      const chosen = pickSupportedRecorderFormat();
      formatRef.current = chosen;

      const recorder = chosen.mime
        ? new MediaRecorder(stream, { mimeType: chosen.mime })
        : new MediaRecorder(stream);

      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        const recordedChunks = chunksRef.current;
        const mimeType =
          recorder.mimeType || formatRef.current.mime || "audio/webm";
        const ext = mimeType.includes("mp4")
          ? "mp4"
          : mimeType.includes("ogg")
          ? "ogg"
          : mimeType.includes("wav")
          ? "wav"
          : formatRef.current.ext || "webm";

        cleanupResources();
        if (unmountedRef.current) return;

        const blob = new Blob(recordedChunks, { type: mimeType });
        if (!blob.size) {
          setStatus("idle");
          setError("Aucun son détecté. Réessayez en parlant plus près du micro.");
          return;
        }

        setStatus("analyzing");
        try {
          await onAudioReady?.(blob, `note.${ext}`);
        } catch (err) {
          if (!unmountedRef.current) {
            setError(err?.message || "Impossible d'analyser la note vocale.");
          }
        } finally {
          if (!unmountedRef.current) {
            setStatus("idle");
            setElapsedSec(0);
          }
        }
      };

      recorder.onerror = () => {
        cleanupResources();
        if (!unmountedRef.current) {
          setStatus("idle");
          setElapsedSec(0);
          setError("Erreur lors de l'enregistrement audio.");
        }
      };

      setElapsedSec(0);
      setStatus("recording");
      recorder.start();

      timerRef.current = setInterval(() => {
        setElapsedSec((prev) => {
          const next = prev + 1;
          if (next >= MAX_DURATION_SEC) {
            stopRecording();
          }
          return next;
        });
      }, 1000);
    } catch (err) {
      cleanupResources();
      setStatus("idle");
      if (err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError") {
        setError("Accès au micro refusé. Autorisez le microphone dans votre navigateur.");
      } else if (err?.name === "NotFoundError") {
        setError("Aucun microphone détecté sur cet appareil.");
      } else {
        setError(err?.message || "Impossible de démarrer le microphone.");
      }
    }
  };

  return (
    <div className="flex flex-col items-start gap-1.5">
      {status === "idle" && (
        <button
          type="button"
          onClick={startRecording}
          disabled={disabled}
          className="inline-flex h-10 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-4 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#1F3A2E] hover:text-[#1F3A2E] disabled:cursor-not-allowed disabled:opacity-45"
        >
          <Mic className="h-3.5 w-3.5 text-[#1F3A2E]" strokeWidth={1.5} />
          <span>{label}</span>
        </button>
      )}

      {status === "recording" && (
        <button
          type="button"
          onClick={stopRecording}
          className="inline-flex h-10 items-center gap-2.5 rounded-full border border-[#B43E2F] bg-[#B43E2F] px-4 text-xs font-medium text-[#F7F5F0] transition-transform duration-150 active:scale-[0.98]"
        >
          <span className="h-2 w-2 rounded-full bg-[#F7F5F0] animate-pulse" />
          <span className="tabular-nums">{formatTimer(elapsedSec)}</span>
          <Square className="h-3 w-3 fill-current" strokeWidth={1.5} />
          <span>Stop</span>
        </button>
      )}

      {status === "analyzing" && (
        <button
          type="button"
          disabled
          className="inline-flex h-10 cursor-wait items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#EFECE5] px-4 text-xs font-medium text-[#6B6860]"
        >
          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1F3A2E]" strokeWidth={1.5} />
          <span>Analyse de la note...</span>
        </button>
      )}

      {error && (
        <p className="text-xs font-medium text-[#B43E2F]" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
