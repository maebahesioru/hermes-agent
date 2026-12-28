import { useCallback, useEffect, useState } from "react";
import { Lightbulb, Plus, RotateCw, Sparkles } from "lucide-react";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { Button } from "@nous-research/ui/ui/components/button";
import { Select, SelectOption } from "@nous-research/ui/ui/components/select";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { H2 } from "@nous-research/ui/ui/components/typography/h2";
import { Card, CardContent } from "@nous-research/ui/ui/components/card";
import { Input } from "@nous-research/ui/ui/components/input";
import { Label } from "@nous-research/ui/ui/components/label";
import { Toast } from "@nous-research/ui/ui/components/toast";
import { useToast } from "@nous-research/ui/hooks/use-toast";
import { api } from "@/lib/api";
import type { Idea, IdeasResponse } from "@/lib/api";
import { errorMessage } from "@/lib/api-error";
import { usePageHeader } from "@/contexts/usePageHeader";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/utils";

const STATUS_ORDER = ["new", "accepted", "later", "done", "rejected"] as const;

export default function IdeasPage() {
  const { t } = useI18n();
  const { setEnd } = usePageHeader();
  const { toast, showToast } = useToast();
  const [data, setData] = useState<IdeasResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [filter, setFilter] = useState<string>("all");
  const [suggesting, setSuggesting] = useState(false);

  // New-idea form state
  const [title, setTitle] = useState("");
  const [reason, setReason] = useState("");
  const [category, setCategory] = useState("面白そう");
  const [adding, setAdding] = useState(false);

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getIdeas();
      setData(res);
      setLoadError(null);
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const handleSuggest = useCallback(async () => {
    setSuggesting(true);
    try {
      const res = await api.suggestIdeas();
      showToast(t.ideas.suggestAdded.replace("{count}", String(res.added_count)));
      await reload();
    } catch (err) {
      showToast(errorMessage(err));
    } finally {
      setSuggesting(false);
    }
  }, [reload, showToast, t]);

  useEffect(() => {
    setEnd(
      <div className="flex items-center gap-2">
        <Button
          ghost
          size="sm"
          onClick={() => void handleSuggest()}
          disabled={suggesting}
          title={t.ideas.suggest}
        >
          <Sparkles className="mr-1 h-4 w-4" />
          {t.ideas.suggest}
        </Button>
        <Button
          ghost
          size="icon"
          onClick={() => void reload()}
          title={t.ideas.reload}
          aria-label={t.ideas.reload}
        >
          <RotateCw className="h-4 w-4" />
        </Button>
      </div>,
    );
    return () => setEnd(null);
  }, [setEnd, handleSuggest, suggesting, t]);

  const handleAdd = useCallback(async () => {
    if (!title.trim() || !reason.trim()) return;
    setAdding(true);
    try {
      await api.addIdea({ title: title.trim(), reason: reason.trim(), category });
      setTitle("");
      setReason("");
      showToast(t.ideas.added);
      await reload();
    } catch (err) {
      showToast(errorMessage(err));
    } finally {
      setAdding(false);
    }
  }, [title, reason, category, reload, showToast, t]);

  const handleStatus = useCallback(
    async (idea: Idea, status: string) => {
      try {
        await api.setIdeaStatus(idea.id, status);
        await reload();
      } catch (err) {
        showToast(errorMessage(err));
      }
    },
    [reload, showToast],
  );

  const ideas = data?.ideas ?? [];
  const visible =
    filter === "all" ? ideas : ideas.filter((i) => i.status === filter);
  const counts = new Map<string, number>();
  for (const idea of ideas) {
    counts.set(idea.status, (counts.get(idea.status) ?? 0) + 1);
  }

  return (
    <div className="flex flex-col gap-4 p-4">
      <div className="flex items-center gap-2">
        <Lightbulb className="h-5 w-5" />
        <H2>{t.ideas.title}</H2>
      </div>
      <p className="text-sm text-muted-foreground">{t.ideas.subtitle}</p>

      <Card>
        <CardContent className="flex flex-col gap-3 pt-4">
          <div className="flex flex-col gap-1">
            <Label htmlFor="idea-title">{t.ideas.addTitle}</Label>
            <Input
              id="idea-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t.ideas.addTitlePlaceholder}
            />
          </div>
          <div className="flex flex-col gap-1">
            <Label htmlFor="idea-reason">{t.ideas.addReason}</Label>
            <Input
              id="idea-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={t.ideas.addReasonPlaceholder}
            />
          </div>
          <div className="flex items-end gap-3">
            <div className="flex flex-col gap-1">
              <Label htmlFor="idea-category">{t.ideas.addCategory}</Label>
              <Select
                id="idea-category"
                value={category}
                onValueChange={(v: string) => setCategory(v)}
              >
                {(data?.categories ?? ["未実施", "面白そう", "将来役立つ"]).map(
                  (c) => (
                    <SelectOption key={c} value={c}>
                      {c}
                    </SelectOption>
                  ),
                )}
              </Select>
            </div>
            <Button
              onClick={() => void handleAdd()}
              disabled={adding || !title.trim() || !reason.trim()}
            >
              <Plus className="mr-1 h-4 w-4" />
              {t.ideas.addButton}
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          outlined={filter !== "all"}
          onClick={() => setFilter("all")}
        >
          {t.ideas.allStatuses} ({ideas.length})
        </Button>
        {STATUS_ORDER.map((s) => (
          <Button
            key={s}
            size="sm"
            outlined={filter !== s}
            onClick={() => setFilter(s)}
          >
            {data?.statuses[s] ?? s} ({counts.get(s) ?? 0})
          </Button>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-10">
          <Spinner />
        </div>
      ) : loadError ? (
        <p className="text-sm text-destructive">{loadError}</p>
      ) : visible.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t.ideas.empty}</p>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {visible.map((idea) => (
            <Card
              key={idea.id}
              className={cn(idea.status === "rejected" && "opacity-60")}
            >
              <CardContent className="flex flex-col gap-2 pt-4">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-medium leading-snug">{idea.title}</span>
                  <Badge>{idea.category}</Badge>
                </div>
                <p className="text-sm text-muted-foreground">{idea.reason}</p>
                <p className="text-xs text-muted-foreground">
                  {idea.source} · {idea.created_at}
                </p>
                <div className="flex flex-wrap gap-1 pt-1">
                  {STATUS_ORDER.filter((s) => s !== idea.status).map((s) => (
                    <Button
                      key={s}
                      size="sm"
                      ghost
                      onClick={() => void handleStatus(idea, s)}
                    >
                      {data?.statuses[s] ?? s}
                    </Button>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
      {toast ? <Toast toast={toast} /> : null}
    </div>
  );
}
