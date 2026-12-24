import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { listNotifications, markAllRead, markRead } from "../api/claims";
import { readableError } from "../api/client";
import { EmptyState, formatDateTime, Loading, Notice } from "../components/common";

export function NotificationsPage() {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["notifications", "page", unreadOnly],
    queryFn: () => listNotifications(unreadOnly),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const readOne = useMutation({ mutationFn: markRead, onSuccess: refresh });
  const readAll = useMutation({ mutationFn: markAllRead, onSuccess: refresh });
  const items = query.data ?? [];

  return (
    <div className="page-stack narrow-page">
      <section className="welcome-row">
        <div>
          <h1>Notifications</h1>
          <p className="page-subtitle">Updates about the claims you're involved in.</p>
        </div>
        <div className="inline-actions">
          <label className="toggle"><input type="checkbox" checked={unreadOnly} onChange={(event) => setUnreadOnly(event.target.checked)} /> Unread only</label>
          <button className="button button-secondary" type="button" disabled={readAll.isPending} onClick={() => readAll.mutate()}>Mark all read</button>
        </div>
      </section>
      {query.isLoading ? <Loading /> : query.isError ? (
        <Notice kind="error">{readableError(query.error)}</Notice>
      ) : items.length === 0 ? (
        <section className="panel"><EmptyState title="Nothing here" description="New updates about your claims will appear here." /></section>
      ) : (
        <ul className="panel notification-list">
          {items.map((item) => (
            <li key={item.id} className={item.read_at ? "" : "notification-unread"}>
              <div>
                <strong>{item.title}</strong>
                <span>{item.body}</span>
                <time>{formatDateTime(item.created_at)}</time>
              </div>
              <div className="inline-actions">
                {item.claim_id && (
                  <Link className="button button-table" to={`/claims/${item.claim_id}`}
                    onClick={() => !item.read_at && readOne.mutate(item.id)}>
                    Open claim
                  </Link>
                )}
                {!item.read_at && (
                  <button className="text-button" type="button" onClick={() => readOne.mutate(item.id)}>Mark read</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
