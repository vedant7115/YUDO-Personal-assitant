import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { FileText, Upload, Trash2, Search, ExternalLink, AlertCircle } from 'lucide-react';
import { deleteDocument, getDocumentFileUrl, getDocuments, uploadDocument, type DocumentItem, errorMessage } from '../lib/api';
import { Card, PageHeader, Spinner, EmptyState, Badge } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Field, Input, Textarea } from '../components/ui/Field';
import { Modal } from '../components/ui/Modal';
import { useToast } from '../components/ui/toastContext';
import { formatDate } from '../lib/format';

const STATUS: Record<DocumentItem['status'], { tone: 'success' | 'warning' | 'danger'; label: string }> = {
  processed: { tone: 'success', label: 'Searchable' },
  pending: { tone: 'warning', label: 'Processing' },
  failed: { tone: 'danger', label: 'Failed' },
};

export function Documents() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [filter, setFilter] = useState('');
  const [uploadOpen, setUploadOpen] = useState(params.get('upload') === '1');
  const [file, setFile] = useState<File | null>(null);
  const [description, setDescription] = useState('');
  const [uploading, setUploading] = useState(false);
  const [toDelete, setToDelete] = useState<DocumentItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = () => getDocuments().then(setDocs).catch((e) => { toast(errorMessage(e), 'error'); setDocs([]); });
  useEffect(() => { load(); }, []);

  // Uploads are processed in the background: while any document is still
  // 'pending', re-check every 3 seconds until it becomes searchable or failed.
  const hasPending = !!docs?.some((d) => d.status === 'pending');
  useEffect(() => {
    if (!hasPending) return;
    const timer = setInterval(() => { getDocuments().then(setDocs).catch(() => {}); }, 3000);
    return () => clearInterval(timer);
  }, [hasPending]);

  const closeUpload = () => {
    setUploadOpen(false);
    if (params.get('upload')) setParams({});
  };

  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!docs || !q) return docs || [];
    return docs.filter((d) => d.name.toLowerCase().includes(q) || d.description?.toLowerCase().includes(q));
  }, [docs, filter]);

  const onUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    try {
      await uploadDocument(file, description.trim(), 'document');
      toast(`"${file.name}" uploaded. It will be searchable in a few seconds.`);
      setFile(null);
      setDescription('');
      closeUpload();
      await load();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setUploading(false);
    }
  };

  // The bucket is private: fetch a 5-minute signed link, then open it.
  // The tab is opened first (synchronously) so popup blockers allow it.
  const openFile = async (d: DocumentItem) => {
    const tab = window.open('', '_blank');
    try {
      const url = await getDocumentFileUrl(d.id);
      if (tab) tab.location.href = url;
      else window.location.href = url;
    } catch (err) {
      tab?.close();
      toast(errorMessage(err), 'error');
    }
  };

  const onDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    try {
      await deleteDocument(toDelete.id);
      setDocs((prev) => prev?.filter((d) => d.id !== toDelete.id) || null);
      toast(`"${toDelete.name}" deleted`);
      setToDelete(null);
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Documents"
        description="Upload files once. Ask YUDO about them any time."
        action={<Button icon={<Upload size={16} />} onClick={() => setUploadOpen(true)}>Upload</Button>}
      />

      {docs === null ? (
        <Spinner label="Loading documents" />
      ) : docs.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FileText size={22} />}
            title="No documents yet"
            body="Upload a certificate, ID, resume or any PDF/text file. Add a short description so YUDO knows what it is."
            action={<Button icon={<Upload size={16} />} onClick={() => setUploadOpen(true)}>Upload your first document</Button>}
          />
        </Card>
      ) : (
        <>
          <div className="relative mb-4 max-w-sm">
            <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter by name or description" className="pl-9" />
          </div>

          <Card className="overflow-hidden">
            <ul className="divide-y divide-line">
              {visible.map((d) => (
                <li key={d.id} className="flex items-center gap-3 px-4 py-3 sm:gap-4 sm:px-5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-muted">
                    <FileText size={18} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink">{d.name}</p>
                    <p className="truncate text-xs text-muted">
                      {d.description || 'No description'} · {d.size_bytes > 0 ? d.size : '—'} · {formatDate(d.date)}
                    </p>
                    {d.status === 'failed' && d.error_message && (
                      <p className="mt-1 flex items-center gap-1 text-xs text-danger"><AlertCircle size={12} /> {d.error_message}</p>
                    )}
                  </div>
                  <span className="hidden sm:inline-flex"><Badge tone={STATUS[d.status]?.tone || 'success'}>{STATUS[d.status]?.label || 'Searchable'}</Badge></span>
                  {d.has_file && (
                    <button onClick={() => openFile(d)} className="rounded-lg p-2 text-muted hover:bg-surface-2 hover:text-ink" aria-label={`Open ${d.name}`}>
                      <ExternalLink size={16} />
                    </button>
                  )}
                  <button onClick={() => setToDelete(d)} className="rounded-lg p-2 text-muted hover:bg-danger/10 hover:text-danger" aria-label={`Delete ${d.name}`}>
                    <Trash2 size={16} />
                  </button>
                </li>
              ))}
              {visible.length === 0 && <li className="px-5 py-8 text-center text-sm text-muted">No documents match "{filter}".</li>}
            </ul>
          </Card>
          <p className="mt-3 text-xs text-muted">{docs.length} document{docs.length === 1 ? '' : 's'}. To search inside them, ask YUDO in chat.</p>
        </>
      )}

      <Modal open={uploadOpen} title="Upload a document" onClose={closeUpload}>
        <form onSubmit={onUpload} className="space-y-4">
          <Field label="File" hint="PDF, TXT, MD or CSV, up to 10 MB. Text inside images isn't read yet.">
            <input
              type="file"
              accept=".pdf,.txt,.md,.csv"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-muted file:mr-3 file:rounded-lg file:border-0 file:bg-accent/10 file:px-3 file:py-2 file:text-sm file:font-medium file:text-accent hover:file:bg-accent/15"
            />
          </Field>
          <Field label="What is this?" hint="e.g. 'My PAN card' or 'Oracle Java certificate, 2025'. YUDO uses this to find it later.">
            <Textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} required placeholder="Short description" />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={closeUpload}>Cancel</Button>
            <Button type="submit" loading={uploading} disabled={!file || !description.trim()}>
              {uploading ? 'Uploading…' : 'Upload'}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!toDelete} title="Delete document?" onClose={() => setToDelete(null)}>
        <p className="text-sm text-muted">
          "{toDelete?.name}" and everything YUDO learned from it will be removed. This can't be undone.
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" loading={deleting} onClick={onDelete} icon={<Trash2 size={16} />}>Delete</Button>
        </div>
      </Modal>
    </div>
  );
}
