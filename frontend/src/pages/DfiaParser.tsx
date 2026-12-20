import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import api from '../api/axios';
import PageHeader from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';

const BASE = '/dfia-parser/documents';

type Doc = {
    id: number; original_filename: string; relative_dir: string; status: string; status_detail: string;
    classification: string; classification_confidence: number | null; licence_number: string; exporter_name: string;
    issue_date: string | null; expiry_date: string | null; item_count: number; extraction_confidence: number | null;
    page_count: number;
    parsed_data?: Record<string, unknown>; field_sources?: Record<string, number[]>;
    validation_issues?: { code: string; severity: string; field: string; message: string; pages: number[] }[];
    classification_evidence?: { reasons: string[] };
};
type Item = { id: number; serial_number: string; description: string; hs_code: string; quantity: string; unit: string; source_page: number | null };
type Stats = { total: number; dfia_identified: number; parsed: number; failed: number; review_required: number; non_dfia: number; duplicates: number; import_items: number; paused: boolean };

const rows = (d: unknown): Doc[] => (Array.isArray(d) ? d : (d as { results?: Doc[] })?.results ?? []);
const pct = (v: number | null) => (v == null ? '—' : `${Math.round(v * 100)}%`);
const errMsg = (e: unknown) => (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Request failed';

async function download(path: string, name: string) {
    const r = await api.get(path, { responseType: 'blob' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(r.data); a.download = name; a.click(); URL.revokeObjectURL(a.href);
}

function ReviewDialog({ id, onClose }: { id: number; onClose: () => void }) {
    const qc = useQueryClient();
    const [pdfUrl, setPdfUrl] = useState<string>();
    const doc = useQuery({ queryKey: ['dfia-doc', id], queryFn: async () => (await api.get(`${BASE}/${id}/`)).data as Doc });
    const items = useQuery({ queryKey: ['dfia-items', id], queryFn: async () => (await api.get(`${BASE}/${id}/items/`)).data as Item[] });
    const logs = useQuery({ queryKey: ['dfia-logs', id], queryFn: async () => (await api.get(`${BASE}/${id}/logs/`)).data as { id: number; at: string; stage: string; level: string; message: string }[] });
    useEffect(() => {
        let url: string | undefined;
        api.get(`${BASE}/${id}/pdf/`, { responseType: 'blob' }).then((r) => { url = URL.createObjectURL(r.data); setPdfUrl(url); }).catch(() => setPdfUrl(undefined));
        return () => { if (url) URL.revokeObjectURL(url); };
    }, [id]);
    const decide = useMutation({
        mutationFn: (what: 'approve' | 'reject') => api.post(`${BASE}/${id}/${what}/`, what === 'reject' ? { reason: 'Rejected in review' } : {}),
        onSuccess: () => { toast.success('Saved'); qc.invalidateQueries({ queryKey: ['dfia-docs'] }); qc.invalidateQueries({ queryKey: ['dfia-stats'] }); onClose(); },
        onError: (e) => toast.error(errMsg(e)),
    });
    const d = doc.data;
    const issues = d?.validation_issues ?? [];
    const flagged = new Set(issues.map((i) => i.field));
    const fields = ['licence_number', 'issue_date', 'expiry_date', 'exporter_name', 'file_number', 'cif_inr', 'cif_fc', 'currency'];
    const blocking = issues.some((i) => i.severity === 'error') || !d?.classification?.startsWith('DFIA');
    return (
        <Dialog open onOpenChange={(o) => !o && onClose()}>
            <DialogContent className="max-w-[95vw] w-[95vw] h-[90vh] flex flex-col">
                <DialogHeader><DialogTitle>{d?.original_filename ?? 'Loading…'}</DialogTitle></DialogHeader>
                <div className="grid grid-cols-2 gap-4 flex-1 min-h-0">
                    {pdfUrl ? <iframe title="Source PDF" src={pdfUrl} className="w-full h-full border rounded" /> : <div className="border rounded p-4 text-sm">PDF unavailable</div>}
                    <div className="overflow-y-auto space-y-4 text-sm">
                        {d && (<>
                            <div className="flex gap-2 items-center flex-wrap">
                                <Badge>{d.classification || 'UNCLASSIFIED'}</Badge><span>confidence {pct(d.classification_confidence)}</span>
                                <span className="text-muted-foreground">{d.classification_evidence?.reasons?.join('; ')}</span>
                            </div>
                            <table className="w-full"><tbody>
                                {fields.map((f) => {
                                    const v = d.parsed_data?.[f] as string | undefined;
                                    const bad = !v || flagged.has(f);
                                    return (<tr key={f} className={bad ? 'bg-amber-50 dark:bg-amber-950' : ''}>
                                        <td className="py-1 pr-3 font-medium">{f}</td>
                                        <td>{v ?? <em className="text-red-600">not found</em>}</td>
                                        <td className="text-muted-foreground">{d.field_sources?.[f] ? `p${d.field_sources[f].join(',')}` : ''}</td>
                                    </tr>);
                                })}
                            </tbody></table>
                            {issues.length > 0 && (<div><h4 className="font-semibold">Validation issues</h4><ul className="list-disc pl-5">
                                {issues.map((i, n) => <li key={n} className={i.severity === 'error' ? 'text-red-600' : 'text-amber-700'}>{i.message}{i.pages.length ? ` (p${i.pages.join(',')})` : ''}</li>)}
                            </ul></div>)}
                            <div><h4 className="font-semibold">Import items ({items.data?.length ?? 0}) — verify against the PDF</h4>
                                <table className="w-full"><thead><tr className="text-left"><th>#</th><th>HS</th><th>Description</th><th>Qty</th><th>Unit</th><th>Pg</th></tr></thead><tbody>
                                    {items.data?.map((i) => <tr key={i.id} className={i.quantity ? '' : 'bg-amber-50 dark:bg-amber-950'}><td>{i.serial_number}</td><td>{i.hs_code}</td><td>{i.description}</td><td>{i.quantity || '—'}</td><td>{i.unit}</td><td>{i.source_page}</td></tr>)}
                                </tbody></table></div>
                            <details><summary className="cursor-pointer font-semibold">Extraction log</summary>
                                <ul className="font-mono text-xs">{logs.data?.map((l) => <li key={l.id}>{l.at.slice(0, 19)} {l.stage} {l.level} {l.message}</li>)}</ul></details>
                        </>)}
                    </div>
                </div>
                <div className="flex justify-end gap-2">
                    <Button variant="outline" onClick={() => decide.mutate('reject')} disabled={decide.isPending}>Reject</Button>
                    <Button onClick={() => decide.mutate('approve')} disabled={decide.isPending || blocking} title={blocking ? 'Resolve errors / uncertain classification first' : ''}>Approve &amp; import</Button>
                </div>
            </DialogContent>
        </Dialog>
    );
}

export default function DfiaParser() {
    const qc = useQueryClient();
    const [search, setSearch] = useState('');
    const [status, setStatus] = useState('');
    const [selected, setSelected] = useState<number[]>([]);
    const [reviewId, setReviewId] = useState<number>();
    const refresh = () => { qc.invalidateQueries({ queryKey: ['dfia-docs'] }); qc.invalidateQueries({ queryKey: ['dfia-stats'] }); };
    const stats = useQuery({ queryKey: ['dfia-stats'], queryFn: async () => (await api.get(`${BASE}/stats/`)).data as Stats, refetchInterval: 5000 });
    const docs = useQuery({ queryKey: ['dfia-docs', search, status], queryFn: async () => rows((await api.get(`${BASE}/`, { params: { search, status: status || undefined } })).data), refetchInterval: 5000 });
    const act = useMutation({
        mutationFn: ({ path, body }: { path: string; body?: object }) => api.post(`${BASE}/${path}/`, body ?? {}),
        onSuccess: (r) => { toast.success(JSON.stringify(r.data)); refresh(); },
        onError: (e) => toast.error(errMsg(e)),
    });
    const s = stats.data;
    const cards: [string, number | undefined][] = [['PDFs discovered', s?.total], ['DFIA identified', s?.dfia_identified], ['Parsed', s?.parsed], ['Failed', s?.failed], ['Review required', s?.review_required], ['Non-DFIA', s?.non_dfia], ['Duplicates', s?.duplicates], ['Import items', s?.import_items]];
    return (
        <div className="space-y-4">
            <PageHeader title="DFIA PDF Parser" description="Scan, classify and review DFIA licence PDFs" />
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                {cards.map(([label, v]) => <Card key={label}><CardContent className="p-4"><div className="text-2xl font-semibold">{v ?? '…'}</div><div className="text-sm text-muted-foreground">{label}</div></CardContent></Card>)}
            </div>
            <div className="flex flex-wrap gap-2 items-center">
                <Input className="max-w-xs" placeholder="Search filename, licence, exporter" value={search} onChange={(e) => setSearch(e.target.value)} />
                <select className="border rounded h-9 px-2 text-sm" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter">
                    <option value="">All statuses</option>
                    {['DISCOVERED', 'QUEUED', 'EXTRACTING', 'REVIEW_REQUIRED', 'COMPLETED', 'FAILED', 'DUPLICATE', 'NON_DFIA', 'REJECTED', 'IMPORTED'].map((x) => <option key={x}>{x}</option>)}
                </select>
                <Button variant="outline" onClick={() => act.mutate({ path: 'scan' })}>Scan directory</Button>
                <Button onClick={() => act.mutate({ path: 'process', body: { all: true } })}>Import all</Button>
                <Button variant="outline" disabled={!selected.length} onClick={() => act.mutate({ path: 'process', body: { ids: selected } })}>Process selected ({selected.length})</Button>
                <Button variant="outline" onClick={() => act.mutate({ path: 'process', body: { failed: true } })}>Retry failed</Button>
                <Button variant="outline" onClick={() => act.mutate({ path: s?.paused ? 'resume' : 'pause' })}>{s?.paused ? 'Resume' : 'Pause'}</Button>
                <Button variant="outline" onClick={() => download(`${BASE}/export/?what=licences`, 'dfia_licences.xlsx')}>Export licences</Button>
                <Button variant="outline" onClick={() => download(`${BASE}/export/?what=items`, 'dfia_items.xlsx')}>Export items</Button>
            </div>
            <div className="overflow-x-auto border rounded">
                <table className="w-full text-sm">
                    <thead><tr className="text-left bg-muted"><th className="p-2" /><th>Filename</th><th>Licence</th><th>Exporter</th><th>Classification</th><th>Issue</th><th>Expiry</th><th>Items</th><th>Conf.</th><th>Status</th><th>Actions</th></tr></thead>
                    <tbody>
                        {docs.data?.map((d) => (
                            <tr key={d.id} className="border-t">
                                <td className="p-2"><input type="checkbox" aria-label={`select ${d.original_filename}`} checked={selected.includes(d.id)} onChange={(e) => setSelected(e.target.checked ? [...selected, d.id] : selected.filter((x) => x !== d.id))} /></td>
                                <td title={d.relative_dir}>{d.original_filename}</td><td>{d.licence_number || '—'}</td><td>{d.exporter_name || '—'}</td>
                                <td>{d.classification || '—'} {d.classification && `(${pct(d.classification_confidence)})`}</td>
                                <td>{d.issue_date ?? '—'}</td><td>{d.expiry_date ?? '—'}</td><td>{d.item_count}</td><td>{pct(d.extraction_confidence)}</td>
                                <td><Badge variant={d.status === 'FAILED' ? 'destructive' : 'secondary'} title={d.status_detail}>{d.status}</Badge></td>
                                <td className="whitespace-nowrap space-x-1">
                                    <Button size="sm" variant="outline" onClick={() => setReviewId(d.id)}>Review</Button>
                                    <Button size="sm" variant="ghost" onClick={() => act.mutate({ path: 'process', body: { ids: [d.id] } })}>Reprocess</Button>
                                </td>
                            </tr>
                        ))}
                        {docs.data?.length === 0 && <tr><td colSpan={11} className="p-6 text-center text-muted-foreground">No documents. Click “Scan directory”.</td></tr>}
                    </tbody>
                </table>
            </div>
            {reviewId && <ReviewDialog id={reviewId} onClose={() => { setReviewId(undefined); refresh(); }} />}
        </div>
    );
}
