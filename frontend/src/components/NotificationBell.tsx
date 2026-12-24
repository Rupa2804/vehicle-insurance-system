import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { listNotifications, markAllRead, markRead, unreadCount } from "../api/claims";
import type { AppNotification } from "../types";
import { formatDateTime } from "./common";

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const count = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: unreadCount,
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  });
  const latest = useQuery({
    queryKey: ["notifications", "latest"],
    queryFn: () => listNotifications(false),
    enabled: open,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const readOne = useMutation({ mutationFn: markRead, onSuccess: refresh });
  const readAll = useMutation({ mutationFn: markAllRead, onSuccess: refresh });

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (!wrapper.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  function openNotification(item: AppNotification) {
    if (!item.read_at) readOne.mutate(item.id);
    setOpen(false);
    if (item.claim_id) navigate(`/claims/${item.claim_id}`);
  }

  const unread = count.data ?? 0;
  return (
    <div className="bell" ref={wrapper}>
      <button
        type="button"
        className="icon-button bell-button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <Bell size={17} />
        {unread > 0 && <span className="bell-count">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="bell-menu" role="menu">
          <div className="bell-menu-head">
            <strong>Notifications</strong>
            <button
              type="button"
              className="text-button"
              disabled={!unread || readAll.isPending}
              onClick={() => readAll.mutate()}
            >
              Mark all read
            </button>
          </div>
          {latest.isLoading ? (
            <p className="bell-empty">Loading…</p>
          ) : (latest.data ?? []).length === 0 ? (
            <p className="bell-empty">You're all caught up.</p>
          ) : (
            <ul className="bell-list">
              {(latest.data ?? []).slice(0, 8).map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    role="menuitem"
                    className={`bell-item ${item.read_at ? "" : "bell-item-unread"}`}
                    onClick={() => openNotification(item)}
                  >
                    <strong>{item.title}</strong>
                    <span>{item.body}</span>
                    <time>{formatDateTime(item.created_at)}</time>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Link className="bell-all" to="/notifications" onClick={() => setOpen(false)}>
            View all notifications
          </Link>
        </div>
      )}
    </div>
  );
}
