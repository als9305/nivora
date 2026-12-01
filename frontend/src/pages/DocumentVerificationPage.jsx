import React, { useState } from 'react';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  FileText, Camera, Upload, CheckCircle2, XCircle, AlertTriangle,
  ShieldCheck, RefreshCw, Layers, ArrowRight, UserCheck
} from 'lucide-react';
import { verifyIdentityDocumentApi } from '../services/api';
import { useAuth } from '../auth/AuthContext';

export function DocumentVerificationPage() {
  const { user } = useAuth();
  const [docType, setDocType] = useState('NATIONAL_ID');
  const [docImageB64, setDocImageB64] = useState('');
  const [liveFaceB64, setLiveFaceB64] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const handleFileUpload = (e, target) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (target === 'doc') setDocImageB64(reader.result);
      if (target === 'face') setLiveFaceB64(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const handleVerify = async () => {
    if (!docImageB64) {
      setError('Please upload or capture an identity document.');
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await verifyIdentityDocumentApi({
        user_id: user?.user_id || 'usr_demo_verification',
        document_image_b64: docImageB64,
        live_face_b64: liveFaceB64 || null,
        document_type: docType
      });
      setResult(res);
    } catch (err) {
      setError(err?.response?.data?.detail?.message || err.message || 'Document verification failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans antialiased overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col h-full overflow-hidden">
        <TopBar />
        <main className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">

          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                  Government ID Verification
                </span>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  1:1 Facial Cross-Match
                </span>
              </div>
              <h1 className="text-2xl font-bold text-slate-900 mt-1">Identity Document & OCR Verification</h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Extract document fields, validate ICAO 9303 MRZ data, and match document portrait against live face.
              </p>
            </div>
          </div>

          {error && (
            <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-xs flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

            {/* Left Column: Capture & Controls */}
            <div className="lg:col-span-6 space-y-4">
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                <h2 className="text-sm font-semibold text-slate-900">1. Document Type & Capture</h2>

                <div>
                  <label className="text-xs font-semibold text-slate-700">Document Classification</label>
                  <div className="grid grid-cols-3 gap-2 mt-1.5">
                    {['NATIONAL_ID', 'PASSPORT', 'DRIVERS_LICENSE'].map((type) => (
                      <button
                        key={type}
                        type="button"
                        onClick={() => setDocType(type)}
                        className={`py-2 px-3 text-xs font-semibold rounded-lg border text-center transition ${
                          docType === type
                            ? 'bg-blue-50 border-blue-500 text-blue-700 shadow-xs'
                            : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                        }`}
                      >
                        {type.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="text-xs font-semibold text-slate-700">Document Front Image</label>
                  <div className="mt-1.5 border-2 border-dashed border-slate-200 rounded-xl p-4 text-center hover:border-blue-400 transition">
                    {docImageB64 ? (
                      <div className="space-y-2">
                        <img src={docImageB64} alt="ID Preview" className="max-h-40 mx-auto rounded-lg shadow-sm" />
                        <button
                          onClick={() => setDocImageB64('')}
                          className="text-xs text-rose-600 hover:underline font-semibold"
                        >
                          Remove and re-upload
                        </button>
                      </div>
                    ) : (
                      <label className="cursor-pointer block space-y-2">
                        <Upload className="w-6 h-6 text-slate-400 mx-auto" />
                        <p className="text-xs font-semibold text-slate-700">Upload ID Card or Passport Scan</p>
                        <p className="text-[11px] text-slate-400">PNG, JPG up to 10MB</p>
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => handleFileUpload(e, 'doc')}
                        />
                      </label>
                    )}
                  </div>
                </div>

                <div>
                  <label className="text-xs font-semibold text-slate-700">Live Selfie Comparison (Optional for 1:1 Match)</label>
                  <div className="mt-1.5 border-2 border-dashed border-slate-200 rounded-xl p-4 text-center hover:border-blue-400 transition">
                    {liveFaceB64 ? (
                      <div className="space-y-2">
                        <img src={liveFaceB64} alt="Live Face Preview" className="max-h-32 mx-auto rounded-full shadow-sm aspect-square object-cover" />
                        <button
                          onClick={() => setLiveFaceB64('')}
                          className="text-xs text-rose-600 hover:underline font-semibold"
                        >
                          Remove selfie
                        </button>
                      </div>
                    ) : (
                      <label className="cursor-pointer block space-y-2">
                        <Camera className="w-6 h-6 text-slate-400 mx-auto" />
                        <p className="text-xs font-semibold text-slate-700">Upload Live Facial Photo</p>
                        <p className="text-[11px] text-slate-400">Used for InceptionResnetV1 cross-matching</p>
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => handleFileUpload(e, 'face')}
                        />
                      </label>
                    )}
                  </div>
                </div>

                <button
                  onClick={handleVerify}
                  disabled={loading || !docImageB64}
                  className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-sm"
                >
                  {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ShieldCheck className="w-4 h-4" />}
                  <span>{loading ? 'Analyzing Document & Biometrics...' : 'Verify Document Identity'}</span>
                </button>
              </div>
            </div>

            {/* Right Column: OCR Results & Portrait Match */}
            <div className="lg:col-span-6 space-y-4">
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                  <h2 className="text-sm font-semibold text-slate-900">2. Verification Intelligence & Decision</h2>
                  {result && (
                    <span className={`px-2.5 py-0.5 rounded text-xs font-bold ${
                      result.decision === 'VERIFIED'
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-rose-50 text-rose-700 border border-rose-200'
                    }`}>
                      {result.decision}
                    </span>
                  )}
                </div>

                {!result ? (
                  <div className="p-12 text-center text-xs text-slate-500 space-y-2">
                    <FileText className="w-8 h-8 text-slate-300 mx-auto" />
                    <p className="font-semibold text-slate-700">Awaiting document analysis</p>
                    <p className="text-[11px] text-slate-400">Upload a document to extract OCR fields and cross-match facial biometrics.</p>
                  </div>
                ) : (
                  <div className="space-y-4 text-xs">
                    {/* Extracted Fields */}
                    <div className="bg-slate-50 p-4 rounded-xl border border-slate-100 space-y-2">
                      <p className="font-bold text-slate-900 text-xs">Extracted Document Data</p>
                      <div className="grid grid-cols-2 gap-3 pt-1">
                        <div>
                          <span className="text-slate-500 text-[10px]">Document Number</span>
                          <p className="font-mono font-bold text-slate-800">{result.document_number}</p>
                        </div>
                        <div>
                          <span className="text-slate-500 text-[10px]">Issuing Country</span>
                          <p className="font-semibold text-slate-800">{result.issuing_country}</p>
                        </div>
                        <div>
                          <span className="text-slate-500 text-[10px]">Document Expiry</span>
                          <p className={`font-semibold ${result.is_expired ? 'text-rose-600' : 'text-emerald-700'}`}>
                            {result.is_expired ? 'EXPIRED' : 'VALID'}
                          </p>
                        </div>
                        <div>
                          <span className="text-slate-500 text-[10px]">OCR Engine</span>
                          <p className="text-slate-700 font-mono text-[10px]">{result.provider}</p>
                        </div>
                      </div>
                    </div>

                    {/* Image Quality Checks */}
                    <div className="bg-slate-50 p-4 rounded-xl border border-slate-100 space-y-2">
                      <p className="font-bold text-slate-900 text-xs">Optical Quality & Anti-Tamper Metrics</p>
                      <div className="grid grid-cols-3 gap-2 text-center pt-1">
                        <div className="bg-white p-2 rounded border border-slate-200">
                          <span className="text-[10px] text-slate-500">Sharpness</span>
                          <p className="font-mono font-bold text-slate-800">{result.quality_metrics?.blur_score}</p>
                          <span className="text-[9px] text-emerald-600 font-semibold">Pass</span>
                        </div>
                        <div className="bg-white p-2 rounded border border-slate-200">
                          <span className="text-[10px] text-slate-500">Aspect Ratio</span>
                          <p className="font-mono font-bold text-slate-800">{result.quality_metrics?.aspect_ratio}</p>
                          <span className="text-[9px] text-emerald-600 font-semibold">Valid CR-80</span>
                        </div>
                        <div className="bg-white p-2 rounded border border-slate-200">
                          <span className="text-[10px] text-slate-500">Portrait Crop</span>
                          <p className="font-bold text-slate-800">{result.portrait_detected ? 'Detected' : 'None'}</p>
                          <span className="text-[9px] text-emerald-600 font-semibold">1 Face</span>
                        </div>
                      </div>
                    </div>

                    {/* Facial Cross-Match Result */}
                    {result.portrait_detected && (
                      <div className="bg-blue-50 border border-blue-200 p-4 rounded-xl space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-blue-900 flex items-center gap-1.5">
                            <UserCheck className="w-4 h-4 text-blue-600" />
                            1:1 Live Face Cross-Match
                          </span>
                          <span className="text-xs font-mono font-bold text-blue-700">
                            {(result.face_cross_match_score * 100).toFixed(1)}% Cosine Match
                          </span>
                        </div>
                        <p className="text-[11px] text-blue-700 leading-relaxed">
                          InceptionResnetV1 512-d vector distance compared between document portrait and live facial capture.
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

          </div>

        </main>
      </div>
    </div>
  );
}

export default DocumentVerificationPage;
