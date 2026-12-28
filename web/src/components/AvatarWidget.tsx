import { useEffect, useState } from "react";
import { Card } from "@nous-research/ui/ui/components/card";
import { api, type AvatarInfo } from "@/lib/api";
import { useI18n } from "@/i18n";

/**
 * Animated persona avatar (full-conditions condition 7).
 *
 * Renders the render produced by the persona pipeline
 * (<hermes home>/assets/persona/avatar_anim.mp4|.gif) served by
 * GET /api/avatar. Prefers the animated render, falls back to a static
 * portrait, and renders nothing when no avatar exists — the widget must
 * never break the sidebar it sits in.
 */
export function AvatarWidget() {
  const { t } = useI18n();
  const [info, setInfo] = useState<AvatarInfo | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getAvatar()
      .then((res) => {
        if (!cancelled) setInfo(res);
      })
      .catch(() => {
        if (!cancelled) setInfo(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!info?.available) return null;

  const label = t.avatar.label;

  return (
    <Card className="flex items-center justify-center px-3 py-3">
      {info.animated?.kind === "video" ? (
        <video
          src={info.animated.url}
          autoPlay
          loop
          muted
          playsInline
          aria-label={label}
          className="max-h-40 w-auto rounded-md"
        />
      ) : info.animated?.kind === "gif" ? (
        <img src={info.animated.url} alt={label} className="max-h-40 w-auto rounded-md" />
      ) : info.static_url ? (
        <img src={info.static_url} alt={label} className="max-h-40 w-auto rounded-md" />
      ) : null}
    </Card>
  );
}
