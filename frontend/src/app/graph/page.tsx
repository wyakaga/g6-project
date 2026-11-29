"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { angka } from "@/lib/format";

type GraphNode = {
  id: string;
  name: string;
  doc_type: string;
  account: string | null;
  degree: number;
};

type GraphEdge = { source: string; target: string; kind: string; weight: number };

type GraphData = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats: { nodes: number; edges: number; by_kind: Record<string, number> };
};

type Positioned = GraphNode & { x: number; y: number };
type Neighbor = { node: Positioned; kind: string; weight: number };

const WIDTH = 1000;
const HEIGHT = 620;

const TYPE_LABEL: Record<string, string> = {
  cash_report: "Cash report",
  mutasi: "Mutasi bank",
  policy: "SOP / Kebijakan",
  bukti: "Foto bukti",
};

const KIND_LABEL: Record<string, string> = {
  transaksi: "transaksi",
  mirip: "mirip (embedding)",
  wiki: "wikilink",
};

const TYPE_COLOR: Record<string, string> = {
  cash_report: "var(--color-accent-text)",
  mutasi: "var(--color-amber-text)",
  policy: "var(--color-rust-text)",
  bukti: "var(--color-text-secondary)",
};

function layout(nodes: GraphNode[], edges: GraphEdge[]): Positioned[] {
  const positions = new Map<string, { x: number; y: number; vx: number; vy: number }>();
  nodes.forEach((node, index) => {
    const angle = (index / Math.max(nodes.length, 1)) * Math.PI * 2;
    const radius = Math.min(WIDTH, HEIGHT) * 0.34;
    positions.set(node.id, {
      x: WIDTH / 2 + Math.cos(angle) * radius,
      y: HEIGHT / 2 + Math.sin(angle) * radius,
      vx: 0,
      vy: 0,
    });
  });

  const iterations = 240;
  for (let step = 0; step < iterations; step += 1) {
    const alpha = 0.08 * (1 - step / iterations) + 0.002;
    for (let i = 0; i < nodes.length; i += 1) {
      const a = positions.get(nodes[i]!.id)!;
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = positions.get(nodes[j]!.id)!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dist = Math.hypot(dx, dy);
        if (dist < 0.01) {
          dx = (i % 3) - 1 || 0.5;
          dy = (j % 3) - 1 || 0.5;
          dist = Math.hypot(dx, dy);
        }
        const force = (2600 / (dist * dist)) * alpha * 60;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
    }
    for (const edge of edges) {
      const a = positions.get(edge.source);
      const b = positions.get(edge.target);
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.hypot(dx, dy) || 1;
      const force = (dist - 90) * 0.012 * alpha * 8 * Math.min(edge.weight, 4);
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }
    for (const node of nodes) {
      const point = positions.get(node.id)!;
      point.vx += (WIDTH / 2 - point.x) * 0.0016;
      point.vy += (HEIGHT / 2 - point.y) * 0.0016;
      point.x += point.vx;
      point.y += point.vy;
      point.vx *= 0.82;
      point.vy *= 0.82;
      point.x = Math.max(24, Math.min(WIDTH - 24, point.x));
      point.y = Math.max(24, Math.min(HEIGHT - 24, point.y));
    }
  }

  return nodes.map((node) => {
    const point = positions.get(node.id)!;
    return { ...node, x: point.x, y: point.y };
  });
}

export default function GraphPage() {
  const router = useRouter();
  const [data, setData] = useState<GraphData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [connectedOnly, setConnectedOnly] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [hover, setHover] = useState<{ node: Positioned; x: number; y: number } | null>(null);

  useEffect(() => {
    api<GraphData>("/api/v1/graph")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat graph."))
      .finally(() => setLoading(false));
  }, []);

  const view = useMemo(() => {
    if (!data) return { nodes: [] as Positioned[], edges: [] as GraphEdge[] };
    const nodes = connectedOnly ? data.nodes.filter((node) => node.degree > 0) : data.nodes;
    const ids = new Set(nodes.map((node) => node.id));
    const edges = connectedOnly
      ? data.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target))
      : data.edges;
    return { nodes: layout(nodes, edges), edges };
  }, [data, connectedOnly]);

  const byId = useMemo(() => {
    const map = new Map<string, Positioned>();
    for (const node of view.nodes) map.set(node.id, node);
    return map;
  }, [view.nodes]);

  const neighbors = useMemo(() => {
    const map = new Map<string, Neighbor[]>();
    if (!selected) return map;
    for (const edge of view.edges) {
      if (edge.source !== selected && edge.target !== selected) continue;
      const otherId = edge.source === selected ? edge.target : edge.source;
      const node = byId.get(otherId);
      if (!node) continue;
      const list = map.get(selected) ?? [];
      const existing = list.find((item) => item.node.id === otherId);
      if (existing) {
        existing.weight += edge.weight;
      } else {
        list.push({ node, kind: edge.kind, weight: edge.weight });
      }
      map.set(selected, list);
    }
    const list = (map.get(selected) ?? []).sort((a, b) => b.weight - a.weight);
    map.set(selected, list);
    return map;
  }, [byId, selected, view.edges]);

  const linkCount = useMemo(() => {
    const set = new Set<string>();
    if (!selected) return set;
    for (const item of neighbors.get(selected) ?? []) set.add(item.node.id);
    return set;
  }, [neighbors, selected]);

  const selectedNode = selected ? byId.get(selected) ?? null : null;
  const selectedLinks = selected ? neighbors.get(selected) ?? [] : [];

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const node of data?.nodes ?? []) counts[node.doc_type] = (counts[node.doc_type] ?? 0) + 1;
    return counts;
  }, [data]);

  function toggle(nodeId: string) {
    setSelected((current) => (current === nodeId ? null : nodeId));
    setHover(null);
  }

  return (
    <main className="mx-auto max-w-7xl space-y-4 px-6 py-6">
      <PageHeader
        title="Graph"
        subtitle="Keterhubungan dokumen: transaksi yang dicatat satu berkas dan dibuktikan berkas lain, plus kemiripan antar SOP."
        actions={
          <label className="flex items-center gap-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={connectedOnly}
              onChange={(event) => setConnectedOnly(event.target.checked)}
            />
            Hanya yang terhubung
          </label>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState /> : null}

      {data ? (
        <div className="grid gap-3 md:grid-cols-4">
          <Stat label="Dokumen" value={angka(data.stats.nodes)} />
          <Stat label="Relasi" value={angka(data.stats.edges)} />
          <Stat label="Relasi transaksi" value={angka(data.stats.by_kind.transaksi ?? 0)} />
          <Stat label="Relasi mirip (SOP)" value={angka(data.stats.by_kind.mirip ?? 0)} />
        </div>
      ) : null}

      <Panel
        title="Peta dokumen"
        subtitle="Klik simpul untuk menyorot relasinya dan melihat daftar dokumen yang terhubung."
      >
        {!loading && !view.nodes.length ? (
          <EmptyState title="Belum ada dokumen" description="Unggah berkas dulu di halaman Upload." />
        ) : (
          <div className="relative">
            <svg
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
              className="h-[560px] w-full"
              role="img"
              aria-label="Graph keterhubungan dokumen"
              onClick={() => setSelected(null)}
            >
              {view.edges.map((edge, index) => {
                const a = byId.get(edge.source);
                const b = byId.get(edge.target);
                if (!a || !b) return null;
                const isSimilar = edge.kind === "mirip";
                const isWiki = edge.kind === "wiki";
                const touchesSelected =
                  selected !== null && (edge.source === selected || edge.target === selected);
                const dimmed = selected !== null && !touchesSelected;
                return (
                  <line
                    key={`${edge.source}-${edge.target}-${index}`}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={
                      touchesSelected
                        ? "var(--color-accent-text)"
                        : isSimilar || isWiki
                          ? "var(--color-accent-text)"
                          : "var(--color-border-strong)"
                    }
                    strokeOpacity={
                      dimmed ? 0.04 : touchesSelected ? 0.95 : isSimilar || isWiki ? 0.55 : 0.4
                    }
                    strokeWidth={
                      touchesSelected
                        ? Math.min(1.4 + edge.weight * 0.5, 4)
                        : isSimilar || isWiki
                          ? 1
                          : Math.min(0.8 + edge.weight * 0.25, 2.4)
                    }
                    strokeDasharray={isSimilar ? "4 4" : isWiki ? "1 3" : undefined}
                  />
                );
              })}
              {view.nodes.map((node) => {
                const isSelected = node.id === selected;
                const isNeighbor = linkCount.has(node.id);
                const dimmed = selected !== null && !isSelected && !isNeighbor;
                const base = 4 + Math.min(node.degree, 10) * 0.7;
                const radius = isSelected ? base + 3.5 : isNeighbor ? base + 1.2 : base;
                return (
                  <g key={node.id}>
                    {isSelected ? (
                      <circle
                        cx={node.x}
                        cy={node.y}
                        r={radius + 5}
                        fill="none"
                        stroke="var(--color-accent-text)"
                        strokeWidth={1.5}
                        strokeOpacity={0.6}
                      />
                    ) : null}
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={radius}
                      fill={TYPE_COLOR[node.doc_type] ?? "var(--color-text-secondary)"}
                      fillOpacity={dimmed ? 0.18 : isSelected || isNeighbor ? 1 : 0.9}
                      stroke={isSelected ? "var(--color-ink)" : "var(--color-surface)"}
                      strokeWidth={isSelected ? 2 : 0.8}
                      className="cursor-pointer hover:stroke-ink"
                      onMouseEnter={() => setHover({ node, x: node.x, y: node.y })}
                      onMouseLeave={() => setHover(null)}
                      onClick={(event) => {
                        event.stopPropagation();
                        toggle(node.id);
                      }}
                    />
                  </g>
                );
              })}
            </svg>

            {hover && !selected ? (
              <div
                className="pointer-events-none absolute z-10 max-w-[260px] rounded-control border border-border bg-surface-raised px-2.5 py-1.5 text-[11px] shadow-lg"
                style={{
                  left: `${(hover.node.x / WIDTH) * 100}%`,
                  top: `${(hover.node.y / HEIGHT) * 100}%`,
                  transform: "translate(-50%, -125%)",
                }}
              >
                <p className="font-medium text-ink">{hover.node.name}</p>
                <p className="text-text-secondary">
                  {TYPE_LABEL[hover.node.doc_type] ?? hover.node.doc_type}
                  {hover.node.account ? ` · ${hover.node.account}` : ""} · {hover.node.degree} relasi
                </p>
              </div>
            ) : null}

            {selectedNode ? (
              <aside className="absolute right-3 top-3 z-20 flex max-h-[500px] w-[300px] flex-col rounded-card border border-border bg-surface-raised shadow-xl">
                <div className="flex items-start justify-between gap-2 border-b border-border px-3 py-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-ink">{selectedNode.name}</p>
                    <p className="text-[10px] text-text-secondary">
                      {TYPE_LABEL[selectedNode.doc_type] ?? selectedNode.doc_type}
                      {selectedNode.account ? ` · ${selectedNode.account}` : ""} ·{" "}
                      {selectedLinks.length} dokumen terhubung
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelected(null)}
                    className="rounded px-1 text-[11px] text-text-secondary hover:text-ink"
                    aria-label="Tutup sorotan"
                  >
                    ✕
                  </button>
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto">
                  {selectedLinks.length ? (
                    <ul className="divide-y divide-border">
                      {selectedLinks.map((link) => (
                        <li key={link.node.id}>
                          <button
                            type="button"
                            onClick={() => toggle(link.node.id)}
                            className="block w-full px-3 py-2 text-left hover:bg-surface-subtle"
                          >
                            <span className="flex items-center justify-between gap-2">
                              <span className="truncate text-[11px] font-medium text-ink">
                                {link.node.name}
                              </span>
                              <span className="flex-shrink-0 rounded bg-surface-subtle px-1.5 py-0.5 text-[9px] text-text-secondary">
                                {KIND_LABEL[link.kind] ?? link.kind}
                              </span>
                            </span>
                            <span className="mt-0.5 block text-[10px] text-text-secondary">
                              {TYPE_LABEL[link.node.doc_type] ?? link.node.doc_type}
                              {link.node.account ? ` · ${link.node.account}` : ""}
                              {link.weight > 1 ? ` · ${link.weight} transaksi` : ""}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="px-3 py-4 text-[11px] text-text-secondary">
                      Dokumen ini belum punya relasi.
                    </p>
                  )}
                </div>
                <div className="border-t border-border px-3 py-2">
                  <button
                    type="button"
                    onClick={() => router.push(`/documents/${selectedNode.id}`)}
                    className="w-full rounded-control bg-accent-fill px-3 py-1.5 text-[11px] font-semibold text-canvas"
                  >
                    Buka dokumen
                  </button>
                </div>
              </aside>
            ) : null}

            <div className="flex flex-wrap items-center gap-4 border-t border-border px-4 py-3 text-[11px] text-text-secondary">
              {Object.entries(TYPE_COLOR).map(([type, color]) => (
                <span key={type} className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />
                  {TYPE_LABEL[type] ?? type} ({angka(typeCounts[type] ?? 0)})
                </span>
              ))}
              <span className="flex items-center gap-1.5">
                <span className="h-0.5 w-6 bg-border-strong" /> transaksi
              </span>
              <span className="flex items-center gap-1.5">
                <span
                  className="h-0.5 w-6"
                  style={{ backgroundImage: "none", borderTop: "1px dashed var(--color-accent-text)" }}
                />
                mirip
              </span>
              <Link href="/documents" className="ml-auto font-medium text-accent-text hover:underline">
                Buka daftar dokumen
              </Link>
            </div>
          </div>
        )}
      </Panel>
    </main>
  );
}
