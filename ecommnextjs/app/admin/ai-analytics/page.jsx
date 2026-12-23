"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Database,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent, CardHeader } from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { aiService } from "@/lib/ai";
import { formatDateTime, getErrorMessage } from "@/lib/utils";

export default function AdminAIAnalyticsPage() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [reindexing, setReindexing] = useState(false);
  const [runningEval, setRunningEval] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await aiService.adminOverview();
      setData(res.data);
    } catch (err) {
      toast.error("Could not load analytics", getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleReindex = async () => {
    setReindexing(true);
    try {
      const res = await aiService.adminReindex(false);
      toast.success(
        "Catalog index synced",
        `Indexed ${res.data.products_embedded} product(s) & ${res.data.policies_embedded} policy chunk(s) in ${res.data.elapsed_ms}ms.`
      );
      await load();
    } catch (err) {
      toast.error("Sync failed", getErrorMessage(err));
    } finally {
      setReindexing(false);
    }
  };

  const handleRunEval = async () => {
    setRunningEval(true);
    try {
      const res = await aiService.adminRunEval();
      toast.success(
        "Evaluation complete",
        `Recall@5: ${(res.data.recall_at_5 * 100).toFixed(1)}% · Tool Acc: ${(res.data.tool_accuracy * 100).toFixed(1)}%`
      );
      await load();
    } catch (err) {
      toast.error("Evaluation failed", getErrorMessage(err));
    } finally {
      setRunningEval(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="h-12 w-72 animate-pulse rounded bg-slate-200" />
        <div className="grid gap-4 md:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      </div>
    );
  }

  const m = data?.metrics || {};
  const idx = data?.index || {};
  const ev = data?.latest_eval || null;
  const ablation = ev?.ablation_json || null;
  const intents = data?.intent_distribution || [];
  const traces = data?.recent_traces || [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations & Quality"
        title="Assistant Analytics"
        description="Live catalog index coverage, search quality benchmarks, latency telemetry, safety checks, and recent request logs."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" size="sm" onClick={handleReindex} disabled={reindexing}>
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${reindexing ? "animate-spin" : ""}`} />
              {reindexing ? "Syncing..." : "Sync Catalog Index"}
            </Button>
            <Button type="button" size="sm" onClick={handleRunEval} disabled={runningEval}>
              <Play className="mr-1.5 h-3.5 w-3.5" />
              {runningEval ? "Running..." : "Run Quality Check"}
            </Button>
          </div>
        }
      />

      {/* Primary KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Catalog Index Coverage"
          value={`${idx.coverage_pct ?? 0}%`}
          sub={`${idx.indexed_products ?? 0}/${idx.total_products ?? 0} products · ${idx.policy_chunks ?? 0} policy docs`}
          icon={<Database className="h-4 w-4 text-emerald-600" />}
        />
        <KpiCard
          label="Latency (P50 / P95)"
          value={`${Math.round(m.p50_latency_ms || 0)}ms / ${Math.round(m.p95_latency_ms || 0)}ms`}
          sub={`Avg first token: ${Math.round(m.avg_ttft_ms || 0)}ms · ${m.total_traces || 0} requests`}
          icon={<Activity className="h-4 w-4 text-sky-600" />}
        />
        <KpiCard
          label="Grounding & Safety"
          value={`${((m.avg_grounding_score || 0) * 100).toFixed(1)}%`}
          sub={`${m.guardrail_blocks || 0} restricted prompts blocked`}
          icon={<ShieldAlert className="h-4 w-4 text-amber-600" />}
        />
        <KpiCard
          label="Conversations & Rating"
          value={`${m.total_conversations || 0}`}
          sub={
            m.satisfaction_pct !== null && m.satisfaction_pct !== undefined
              ? `${m.satisfaction_pct}% helpful ratings · ${m.total_messages || 0} messages`
              : `${m.total_messages || 0} total messages`
          }
          icon={<Sparkles className="h-4 w-4 text-violet-600" />}
        />
      </div>

      {/* Benchmark & Intent Distribution */}
      <div className="grid gap-6 lg:grid-cols-[1.3fr_0.9fr]">
        <Card>
          <CardHeader>
            <h2 className="text-lg font-bold text-slate-950">Search Quality Benchmark</h2>
            <p className="mt-1 text-sm text-slate-500">
              {ev
                ? `${ev.dataset_size} test cases · Last run ${formatDateTime(ev.created_at)}`
                : "No quality runs yet — click 'Run Quality Check' above."}
            </p>
          </CardHeader>
          <CardContent className="space-y-5">
            {ev && ablation ? (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <MiniMetric label="Hybrid Recall@5" value={`${(ev.recall_at_5 * 100).toFixed(1)}%`} />
                  <MiniMetric label="MRR" value={ev.mrr.toFixed(3)} />
                  <MiniMetric label="Action Accuracy" value={`${(ev.tool_accuracy * 100).toFixed(1)}%`} />
                  <MiniMetric label="Safety Block" value={`${(ev.guardrail_block_rate * 100).toFixed(0)}%`} />
                </div>

                <div className="space-y-3 border-t border-slate-100 pt-4">
                  {["keyword", "dense", "hybrid"].map((mode) => {
                    const stats = ablation[mode];
                    if (!stats) return null;
                    const barColor =
                      mode === "hybrid"
                        ? "bg-emerald-600"
                        : mode === "dense"
                          ? "bg-sky-500"
                          : "bg-slate-400";
                    return (
                      <div key={mode} className="space-y-1">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-bold uppercase tracking-wide text-slate-800">
                            {mode === "hybrid"
                              ? "Hybrid Rank Fusion"
                              : mode === "dense"
                                ? "Semantic Vector Search"
                                : "Keyword Search"}
                          </span>
                          <span className="font-mono text-slate-600">
                            R@5 {(stats.recall_at_5 * 100).toFixed(1)}% · MRR {stats.mrr.toFixed(3)} · {stats.avg_latency_ms}ms
                          </span>
                        </div>
                        <div className="h-3 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full rounded-full ${barColor} transition-all`}
                            style={{ width: `${Math.max(4, stats.recall_at_5 * 100)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <p className="text-sm text-slate-500">Run the quality check to inspect retrieval accuracy benchmarks.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-lg font-bold text-slate-950">Intent Distribution</h2>
            <p className="mt-1 text-sm text-slate-500">Breakdown of shopper requests by category.</p>
          </CardHeader>
          <CardContent>
            {intents.length === 0 ? (
              <p className="text-sm text-slate-500">No requests logged yet.</p>
            ) : (
              <div className="space-y-3">
                {intents.map((item) => {
                  const pct = m.total_traces ? (item.count / m.total_traces) * 100 : 0;
                  return (
                    <div key={item.intent}>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="font-mono font-semibold text-slate-800">{item.intent}</span>
                        <span className="text-slate-500">
                          {item.count} ({pct.toFixed(0)}%)
                        </span>
                      </div>
                      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-slate-950"
                          style={{ width: `${Math.max(6, pct)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Trace Explorer */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-bold text-slate-950">Recent Request Log</h2>
          <p className="mt-1 text-sm text-slate-500">
            Per-request latency, verification score, and safety outcomes.
          </p>
        </CardHeader>
        <CardContent>
          {traces.length === 0 ? (
            <p className="text-sm text-slate-500">No activity yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-xs">
                <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Query</th>
                    <th className="py-2 pr-3">Intent</th>
                    <th className="py-2 pr-3">Actions</th>
                    <th className="py-2 pr-3">Lookup / Total</th>
                    <th className="py-2 pr-3">Verified</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {traces.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-50">
                      <td className="max-w-[260px] truncate py-2.5 pr-3 font-medium text-slate-900">
                        {t.query_preview}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-700">{t.intent}</td>
                      <td className="py-2.5 pr-3 text-slate-600">
                        {t.tool_names?.length ? t.tool_names.join(", ") : "—"}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-slate-700">
                        {t.retrieval_latency_ms} / {t.total_latency_ms}ms
                      </td>
                      <td className="py-2.5 pr-3 font-semibold text-emerald-700">
                        {t.grounding_score !== null && t.grounding_score !== undefined
                          ? `${Math.round(t.grounding_score * 100)}%`
                          : "—"}
                      </td>
                      <td className="py-2.5">
                        {t.guardrail_triggered ? (
                          <Badge status="pending">Blocked</Badge>
                        ) : t.error_message ? (
                          <Badge status="failed">Error</Badge>
                        ) : (
                          <Badge status="success">OK</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function KpiCard({ label, value, sub, icon }) {
  return (
    <Card>
      <CardContent>
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium text-slate-500">{label}</p>
          {icon}
        </div>
        <p className="mt-2 text-2xl font-black tracking-tight text-slate-950">{value}</p>
        <p className="mt-1 text-[11px] text-slate-500">{sub}</p>
      </CardContent>
    </Card>
  );
}

function MiniMetric({ label, value }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-1 font-mono text-lg font-black text-slate-950">{value}</p>
    </div>
  );
}
