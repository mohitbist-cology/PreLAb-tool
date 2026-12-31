import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  RotateCcw,
  Ruler,
  Sparkles,
  Upload,
  Video,
  VideoOff,
} from 'lucide-react';
import { apiFetch } from '../api';
import { useApp } from '../context/AppContext';
import { Subject } from '../types';
import { Badge, Button, Card, FieldLabel, Input, Modal, Select } from '../components/ui';

interface Pt {
  x: number; // normalized 0..1 relative to image container
  y: number;
}

const REFERENCE_GUIDE = [
  {
    stage: 'Pup (Neonatal)',
    male: 'Longer anogenital distance (≈ 1.5–2× longer than female). Larger genital papilla; dark scrotal spot visible in pigmented strains; nipples absent.',
    female: 'Short anogenital distance (genital papilla sits very close to anus). Smaller papilla; faint nipple rows often visible around day 7–14.',
  },
  {
    stage: 'Weanling (3–4 wks)',
    male: 'Clearly wider space between anus and prepuce/penis. Genital papilla protrudes more prominently; early testicular descent may begin.',
    female: 'Narrow gap between anus and urethral/vaginal opening. Flatter, smaller papilla; distinct mammary nipple lines visible.',
  },
  {
    stage: 'Adult',
    male: 'Markedly longer AGD with prominent descended scrotal sacs (testes visible/palpable between anus and penis).',
    female: 'Short AGD with vaginal opening directly between anus and urinary papilla; no scrotal sacs; visible mammary nipples.',
  },
];

export const SexIdentifierPage: React.FC = () => {
  const { activeProject, user, toast, dataVersion } = useApp();
  const [aiStatus, setAiStatus] = useState<{ ai_configured: boolean; model?: string | null; message?: string } | null>(null);
  const [species, setSpecies] = useState<'Rat' | 'Mouse'>('Rat');
  const [ageStage, setAgeStage] = useState<'Pup (Neonatal)' | 'Weanling (3–4 wks)' | 'Adult'>('Adult');

  // Camera & image state
  const [cameraOn, setCameraOn] = useState(false);
  const [imageDataUrl, setImageDataUrl] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const imgBoxRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // Digital AGD Ruler state
  const [toolMode, setToolMode] = useState<'none' | 'calibrate' | 'agd'>('none');
  const [knownMm, setKnownMm] = useState('10');
  const [calPts, setCalPts] = useState<Pt[]>([]);
  const [agdPts, setAgdPts] = useState<Pt[]>([]);

  // AI prediction state
  const [analyzing, setAnalyzing] = useState(false);
  const [aiResult, setAiResult] = useState<any | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);
  const [resultModalOpen, setResultModalOpen] = useState(false);

  // Save to subject state
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState('');
  const [confirmedSex, setConfirmedSex] = useState<'Male' | 'Female'>('Male');
  const [saveNotes, setSaveNotes] = useState('');
  const [saving, setSaving] = useState(false);

  const canEdit = user?.role === 'PI' || user?.role === 'Researcher';

  useEffect(() => {
    apiFetch('/sex-id/status')
      .then(setAiStatus)
      .catch(() => setAiStatus({ ai_configured: false, message: 'Unable to check AI status.' }));
  }, []);

  useEffect(() => {
    if (!activeProject) {
      setSubjects([]);
      return;
    }
    apiFetch<Subject[]>(`/subjects/project/${activeProject.id}`)
      .then(setSubjects)
      .catch(() => setSubjects([]));
  }, [activeProject?.id, dataVersion]);

  // Cleanup camera on unmount
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOn(false);
  };

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOn(true);
      setImageDataUrl(null);
      setAiResult(null);
      setAiError(null);
      setCalPts([]);
      setAgdPts([]);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 60);
    } catch (err: any) {
      toast('Camera access unavailable or denied. You can still upload a photo.', 'error');
    }
  };

  const captureFrame = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.9);
    setImageDataUrl(dataUrl);
    setCalPts([]);
    setAgdPts([]);
    setAiResult(null);
    setAiError(null);
    stopCamera();
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        stopCamera();
        setImageDataUrl(reader.result);
        setCalPts([]);
        setAgdPts([]);
        setAiResult(null);
        setAiError(null);
      }
    };
    reader.readAsDataURL(file);
    if (fileRef.current) fileRef.current.value = '';
  };

  const handleCanvasTap = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!imgBoxRef.current || toolMode === 'none') return;
    const rect = imgBoxRef.current.getBoundingClientRect();
    const pt = {
      x: Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)),
    };
    if (toolMode === 'calibrate') {
      setCalPts((prev) => (prev.length >= 2 ? [pt] : [...prev, pt]));
    } else if (toolMode === 'agd') {
      setAgdPts((prev) => (prev.length >= 2 ? [pt] : [...prev, pt]));
    }
  };

  const dist = (a: Pt, b: Pt) => Math.hypot(b.x - a.x, b.y - a.y);
  const pxPerUnitKnown = calPts.length === 2 ? dist(calPts[0], calPts[1]) : null;
  const agdNormDist = agdPts.length === 2 ? dist(agdPts[0], agdPts[1]) : null;
  const agdMm =
    pxPerUnitKnown && agdNormDist && Number(knownMm) > 0
      ? Number(((agdNormDist / pxPerUnitKnown) * Number(knownMm)).toFixed(2))
      : null;

  const selectedSubject = subjects.find((s) => String(s.id) === selectedSubjectId) ?? null;
  const agdIndex =
    agdMm != null && selectedSubject && selectedSubject.latest_weight_g > 0
      ? Number((agdMm / Math.cbrt(selectedSubject.latest_weight_g)).toFixed(4))
      : null;

  const handleAnalyzeAI = async () => {
    if (!imageDataUrl) return;
    setAnalyzing(true);
    setAiResult(null);
    setAiError(null);
    try {
      const res = await apiFetch('/sex-id/analyze', {
        method: 'POST',
        body: JSON.stringify({
          image_base64: imageDataUrl,
          species,
          age_stage: ageStage,
        }),
      });
      setAiResult(res);
      setResultModalOpen(true);
      if (res.predicted_sex === 'Male' || res.predicted_sex === 'Female') {
        setConfirmedSex(res.predicted_sex);
      }
      toast(`AI Result: ${res.predicted_sex} (${res.confidence} confidence)`, 'success');
    } catch (err: any) {
      setAiError(err.message);
      toast(err.message || 'AI analysis failed', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSaveToSubject = async () => {
    if (!selectedSubjectId) {
      toast('Select an Animal ID first.', 'info');
      return;
    }
    setSaving(true);
    try {
      const method = aiResult ? 'AI-Assisted + Verified' : agdMm != null ? 'AGD Ruler' : 'Manual Visual Check';
      await apiFetch('/sex-id/apply', {
        method: 'POST',
        body: JSON.stringify({
          subject_id: Number(selectedSubjectId),
          confirmed_sex: confirmedSex,
          method,
          agd_mm: agdMm,
          notes: saveNotes || null,
        }),
      });
      toast(`Saved confirmed sex (${confirmedSex}) to ${selectedSubject?.animal_id}`, 'success');
      setSaveNotes('');
      if (activeProject) {
        const refreshed = await apiFetch<Subject[]>(`/subjects/project/${activeProject.id}`);
        setSubjects(refreshed);
      }
    } catch (err: any) {
      toast(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const activeGuide = REFERENCE_GUIDE.find((g) => g.stage === ageStage) ?? REFERENCE_GUIDE[2];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 dark:text-white">Rodent Sex Identifier (AGD & AI Assist)</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Live camera or photo upload with a Digital Anogenital Distance (AGD) ruler, reference anatomy guide, and optional Gemini Vision AI assist.
          </p>
        </div>
        {aiStatus && (
          <Badge tone={aiStatus.ai_configured ? 'green' : 'amber'}>
            {aiStatus.ai_configured ? 'AI Vision Ready' : 'Offline AGD Mode (No API Key)'}
          </Badge>
        )}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Left: Camera / Photo + Interactive Ruler */}
        <Card
          title="1. Capture or Upload Anogenital Photo"
          subtitle="Place a mm ruler beside the animal for calibrated AGD measurement."
          className="xl:col-span-7"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {!cameraOn ? (
                <Button size="sm" onClick={startCamera}>
                  <Video className="w-3.5 h-3.5" /> Live Camera
                </Button>
              ) : (
                <Button size="sm" variant="danger" onClick={stopCamera}>
                  <VideoOff className="w-3.5 h-3.5" /> Stop Camera
                </Button>
              )}
              <input ref={fileRef} type="file" accept="image/*" capture="environment" onChange={handleFileUpload} className="hidden" />
              <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()}>
                <Upload className="w-3.5 h-3.5" /> Upload Photo
              </Button>
            </div>
          }
        >
          <div className="grid grid-cols-2 gap-3 mb-3">
            <div>
              <FieldLabel>Species</FieldLabel>
              <Select value={species} onChange={(e) => setSpecies(e.target.value as any)}>
                <option value="Rat">Rat</option>
                <option value="Mouse">Mouse</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Age Stage</FieldLabel>
              <Select value={ageStage} onChange={(e) => setAgeStage(e.target.value as any)}>
                <option value="Pup (Neonatal)">Pup (Neonatal)</option>
                <option value="Weanling (3–4 wks)">Weanling (3–4 wks)</option>
                <option value="Adult">Adult</option>
              </Select>
            </div>
          </div>

          {cameraOn && (
            <div className="space-y-3">
              <div className="relative rounded-xl overflow-hidden bg-black aspect-[4/3]">
                <video ref={videoRef} playsInline muted className="w-full h-full object-cover" />
              </div>
              <Button className="w-full" onClick={captureFrame}>
                <Camera className="w-4 h-4" /> Capture Snapshot
              </Button>
            </div>
          )}

          {!cameraOn && !imageDataUrl && (
            <div className="rounded-xl border-2 border-dashed border-slate-300 dark:border-navy-700 py-14 px-6 text-center bg-slate-50/70 dark:bg-navy-950/40">
              <Camera className="w-9 h-9 mx-auto text-slate-400 mb-2" />
              <p className="text-sm font-medium text-navy-900 dark:text-slate-100">Open Live Camera or Upload a Photo</p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">
                Hold the camera squarely above the anogenital region in bright, even lighting. Include a mm ruler for calibrated AGD measurement.
              </p>
            </div>
          )}

          {!cameraOn && imageDataUrl && (
            <div className="space-y-3">
              {/* Tool buttons */}
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant={toolMode === 'calibrate' ? 'secondary' : 'outline'}
                  onClick={() => setToolMode(toolMode === 'calibrate' ? 'none' : 'calibrate')}
                >
                  <Ruler className="w-3.5 h-3.5" /> 1. Calibrate Ruler ({calPts.length}/2)
                </Button>
                <Input
                  type="number"
                  step="any"
                  min="0.1"
                  className="w-20 py-1 px-2 text-xs"
                  value={knownMm}
                  onChange={(e) => setKnownMm(e.target.value)}
                  title="Known reference length in mm"
                />
                <span className="text-xs text-slate-500">mm</span>
                <Button
                  size="sm"
                  variant={toolMode === 'agd' ? 'primary' : 'outline'}
                  onClick={() => setToolMode(toolMode === 'agd' ? 'none' : 'agd')}
                >
                  2. Tap AGD ({agdPts.length}/2)
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => { setCalPts([]); setAgdPts([]); setToolMode('none'); }}
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Reset Points
                </Button>
              </div>

              {toolMode !== 'none' && (
                <div className="text-xs px-3 py-1.5 rounded-lg bg-teal-50 dark:bg-teal-900/30 text-teal-800 dark:text-teal-200 border border-teal-200 dark:border-teal-700">
                  {toolMode === 'calibrate'
                    ? `Tap 2 points on the visible ruler separated by ${knownMm} mm.`
                    : 'Tap point 1 at the anus center, then point 2 at the genital papilla center.'}
                </div>
              )}

              {/* Interactive Image + SVG Measurement Overlay */}
              <div
                ref={imgBoxRef}
                onClick={handleCanvasTap}
                className={`relative rounded-xl overflow-hidden bg-slate-900 select-none ${toolMode !== 'none' ? 'cursor-crosshair' : ''}`}
              >
                <img src={imageDataUrl} alt="Rodent anogenital capture" className="w-full h-auto block max-h-[460px] object-contain mx-auto" />
                <svg className="absolute inset-0 w-full h-full pointer-events-none">
                  {calPts.length === 2 && (
                    <line
                      x1={`${calPts[0].x * 100}%`} y1={`${calPts[0].y * 100}%`}
                      x2={`${calPts[1].x * 100}%`} y2={`${calPts[1].y * 100}%`}
                      stroke="#f59e0b" strokeWidth="3" strokeDasharray="6 4"
                    />
                  )}
                  {calPts.map((p, i) => (
                    <circle key={`c-${i}`} cx={`${p.x * 100}%`} cy={`${p.y * 100}%`} r="6" fill="#f59e0b" stroke="#fff" strokeWidth="2" />
                  ))}
                  {agdPts.length === 2 && (
                    <line
                      x1={`${agdPts[0].x * 100}%`} y1={`${agdPts[0].y * 100}%`}
                      x2={`${agdPts[1].x * 100}%`} y2={`${agdPts[1].y * 100}%`}
                      stroke="#14b8a6" strokeWidth="3"
                    />
                  )}
                  {agdPts.map((p, i) => (
                    <circle key={`a-${i}`} cx={`${p.x * 100}%`} cy={`${p.y * 100}%`} r="6" fill="#14b8a6" stroke="#fff" strokeWidth="2" />
                  ))}
                </svg>
              </div>

              {/* AGD Readout + AI Button */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs tabular-nums">
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                  <div className="text-slate-500">Measured AGD</div>
                  <div className="text-lg font-bold text-teal-700 dark:text-teal-300">{agdMm != null ? `${agdMm} mm` : '—'}</div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                  <div className="text-slate-500">AGD Index (AGD / BW^⅓)</div>
                  <div className="text-lg font-bold text-navy-900 dark:text-white">{agdIndex != null ? agdIndex : '—'}</div>
                </div>
                <div className="col-span-2 sm:col-span-1 flex items-stretch">
                  <Button
                    className="w-full"
                    variant="secondary"
                    onClick={handleAnalyzeAI}
                    disabled={analyzing}
                  >
                    <Sparkles className="w-4 h-4" /> {analyzing ? 'Analyzing…' : 'Analyze with AI'}
                  </Button>
                </div>
              </div>

              {aiError && (
                <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 dark:bg-amber-950/40 dark:border-amber-700 dark:text-amber-200 text-xs">
                  {aiError}
                </div>
              )}

              {aiResult && (
                <div className="p-4 rounded-xl bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-700 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-navy-900 dark:text-white">
                      AI Suggested Sex: {aiResult.predicted_sex}
                    </span>
                    <Badge tone={aiResult.confidence === 'High' ? 'green' : aiResult.confidence === 'Medium' ? 'teal' : 'amber'}>
                      {aiResult.confidence} Confidence
                    </Badge>
                  </div>
                  <p className="text-slate-700 dark:text-slate-200"><strong>Observed Cues:</strong> {aiResult.reasoning}</p>
                  {aiResult.limitations && <p className="text-slate-500 dark:text-slate-400"><strong>Caveat:</strong> {aiResult.limitations}</p>}
                  <p className="text-[11px] italic text-amber-800 dark:text-amber-300 pt-1">{aiResult.disclaimer}</p>
                </div>
              )}
            </div>
          )}
        </Card>

        {/* Right: Reference Guide + Confirm & Save */}
        <div className="xl:col-span-5 space-y-5">
          <Card title={`2. Reference Guide — ${species} (${activeGuide.stage})`} subtitle="Always verify visually before finalizing records">
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-lg bg-blue-50 dark:bg-navy-950 border border-blue-200 dark:border-navy-700">
                <div className="font-bold text-navy-900 dark:text-blue-300 mb-1">Male Criteria</div>
                <p className="text-slate-700 dark:text-slate-300 leading-relaxed">{activeGuide.male}</p>
              </div>
              <div className="p-3 rounded-lg bg-pink-50 dark:bg-navy-950 border border-pink-200 dark:border-navy-700">
                <div className="font-bold text-navy-900 dark:text-pink-300 mb-1">Female Criteria</div>
                <p className="text-slate-700 dark:text-slate-300 leading-relaxed">{activeGuide.female}</p>
              </div>
              <p className="text-[11px] text-slate-500 italic">
                Compare littermates of the same age/strain side-by-side when sexing neonatal pups.
              </p>
            </div>
          </Card>

          <Card title="3. Confirm & Save to Animal Record" subtitle="Logs sex, AGD (mm), and verification method to Audit Trail">
            <div className="space-y-3">
              <div>
                <FieldLabel>Select Animal ID</FieldLabel>
                <Select value={selectedSubjectId} onChange={(e) => setSelectedSubjectId(e.target.value)}>
                  <option value="">— Choose Animal —</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.animal_id} ({s.latest_weight_g} g • currently {s.sex})
                    </option>
                  ))}
                </Select>
              </div>

              <div>
                <FieldLabel>Confirmed Sex (Researcher Verified)</FieldLabel>
                <div className="grid grid-cols-2 gap-2">
                  {(['Male', 'Female'] as const).map((sx) => (
                    <button
                      key={sx}
                      type="button"
                      onClick={() => setConfirmedSex(sx)}
                      className={`py-2.5 rounded-lg border-2 text-sm font-semibold transition-colors ${
                        confirmedSex === sx
                          ? 'bg-teal-700 text-white border-teal-700'
                          : 'bg-white dark:bg-navy-950 border-slate-200 dark:border-navy-700 text-slate-700 dark:text-slate-200'
                      }`}
                    >
                      {sx}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <FieldLabel>Notes (optional)</FieldLabel>
                <Input value={saveNotes} onChange={(e) => setSaveNotes(e.target.value)} placeholder="e.g., Clear scrotal descent observed" />
              </div>

              <Button className="w-full" onClick={handleSaveToSubject} disabled={!canEdit || !selectedSubjectId || saving}>
                <CheckCircle2 className="w-4 h-4" /> {saving ? 'Saving…' : 'Confirm & Save to Groups & Animals'}
              </Button>
              {!canEdit && <p className="text-[11px] text-slate-500">Only PI or Researcher roles can update animal sex records.</p>}
            </div>
          </Card>

          {aiStatus && !aiStatus.ai_configured && (
            <Card title="Enable Optional AI Vision (Free Tier)">
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                To activate the <strong>Analyze with AI</strong> button on your live Render app:
              </p>
              <ol className="list-decimal pl-4 mt-2 text-xs text-slate-600 dark:text-slate-300 space-y-1">
                <li>Get a free API key at <strong>aistudio.google.com</strong> (Get API Key).</li>
                <li>Open Render → <code>prelab-toolkit</code> → <strong>Environment</strong>.</li>
                <li>Add variable <code>GEMINI_API_KEY</code> and paste your key → Save (auto-restarts!).</li>
              </ol>
            </Card>
          )}
        </div>
      </div>

      {/* Clear Pop-up Modal displaying AI Sex Identification Result */}
      <Modal
        open={resultModalOpen && Boolean(aiResult)}
        onClose={() => setResultModalOpen(false)}
        title="AI Sex Identification Result"
        size="md"
      >
        {aiResult && (
          <div className="space-y-4">
            <div
              className={`rounded-xl p-5 text-center border-2 ${
                aiResult.predicted_sex === 'Male'
                  ? 'bg-blue-50 border-blue-300 dark:bg-blue-950/40 dark:border-blue-700'
                  : aiResult.predicted_sex === 'Female'
                  ? 'bg-pink-50 border-pink-300 dark:bg-pink-950/40 dark:border-pink-700'
                  : 'bg-amber-50 border-amber-300 dark:bg-amber-950/40 dark:border-amber-700'
              }`}
            >
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Suggested Sex ({species} • {ageStage})
              </div>
              <div className="text-4xl font-extrabold text-navy-900 dark:text-white mt-1">
                {aiResult.predicted_sex}
              </div>
              <div className="mt-2">
                <Badge tone={aiResult.confidence === 'High' ? 'green' : aiResult.confidence === 'Medium' ? 'teal' : 'amber'}>
                  {aiResult.confidence} Confidence
                </Badge>
              </div>
            </div>

            <div className="space-y-2 text-xs">
              <p className="text-slate-700 dark:text-slate-200 leading-relaxed">
                <strong>Observed Anatomical Cues:</strong> {aiResult.reasoning || '—'}
              </p>
              {aiResult.limitations && (
                <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                  <strong>Caveat:</strong> {aiResult.limitations}
                </p>
              )}
              <p className="text-[11px] italic text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 p-2.5 rounded-lg border border-amber-200 dark:border-amber-700/60">
                {aiResult.disclaimer}
              </p>
            </div>

            <div className="flex flex-col sm:flex-row gap-2 pt-1">
              <Button variant="outline" className="flex-1" onClick={() => setResultModalOpen(false)}>
                Close & Review
              </Button>
              {(aiResult.predicted_sex === 'Male' || aiResult.predicted_sex === 'Female') && (
                <Button
                  className="flex-1"
                  onClick={() => {
                    setConfirmedSex(aiResult.predicted_sex);
                    setResultModalOpen(false);
                    toast(`Selected ${aiResult.predicted_sex} — choose an Animal ID and click Save.`, 'info');
                  }}
                >
                  <CheckCircle2 className="w-4 h-4" /> Use {aiResult.predicted_sex}
                </Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
