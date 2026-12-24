import "@livekit/components-styles";
import { LiveKitRoom, VideoConference } from "@livekit/components-react";
import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, ShieldCheck, Video } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { endVideoSession, getVideoToken } from "../api/claims";
import { readableError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Notice } from "../components/common";
import type { VideoToken } from "../types";

/**
 * Joins a video inspection. The token comes from our backend only when the
 * person presses Join; it is valid for this room for 15 minutes. Nothing here
 * starts a recording.
 */
export function VideoSessionPage() {
  const sessionId = Number(useParams().sessionId);
  const inspectionId = useSearchParams()[0].get("inspection");
  const back = inspectionId ? `/inspections/${inspectionId}` : "/";
  const { user } = useAuth();
  const navigate = useNavigate();
  const [connection, setConnection] = useState<VideoToken | null>(null);
  const [error, setError] = useState("");
  const join = useMutation({
    mutationFn: () => getVideoToken(sessionId),
    onSuccess: (token) => {
      setError("");
      setConnection(token);
    },
    onError: (problem) => setError(readableError(problem)),
  });
  const end = useMutation({
    mutationFn: () => endVideoSession(sessionId),
    onSuccess: () => navigate(back),
    onError: (problem) => setError(readableError(problem)),
  });

  if (connection) {
    return (
      <div className="video-page" data-lk-theme="default">
        <div className="video-bar">
          <span><ShieldCheck size={15} /> Not recorded · Only you and the {user?.role === "SURVEYOR" ? "customer" : "surveyor"} are in this call</span>
          {user?.role === "SURVEYOR" && (
            <button className="button button-secondary" type="button" disabled={end.isPending}
              onClick={() => window.confirm("End the call for everyone?") && end.mutate()}>
              End inspection call
            </button>
          )}
        </div>
        {error && <Notice kind="error">{error}</Notice>}
        <LiveKitRoom
          className="video-room"
          serverUrl={connection.server_url}
          token={connection.token}
          connect
          video
          audio
          onDisconnected={() => navigate(back)}
          onError={(problem) => setError(problem.message)}
        >
          <VideoConference />
        </LiveKitRoom>
      </div>
    );
  }

  return (
    <div className="page-stack narrow-page">
      <Link className="back-link" to={back}><ArrowLeft size={15} /> Back to inspection</Link>
      <section className="panel join-card">
        <div className="join-icon"><Video size={22} /></div>
        <h1>Video inspection</h1>
        <p className="page-subtitle">
          Your browser will ask to use your camera and microphone. The call is between you and the
          {user?.role === "SURVEYOR" ? " customer" : " surveyor"} only, and it is <strong>not recorded</strong>.
        </p>
        {user?.role === "CUSTOMER" && (
          <ul className="join-tips">
            <li>Park somewhere safe with good light.</li>
            <li>Use your phone's rear camera to show the damage.</li>
            <li>Have your registration and odometer ready to show.</li>
          </ul>
        )}
        {error && <Notice kind="error">{error}</Notice>}
        <button className="button button-primary submit-wide" type="button" disabled={join.isPending} onClick={() => join.mutate()}>
          {join.isPending ? "Connecting…" : "Join call"}
        </button>
      </section>
    </div>
  );
}
