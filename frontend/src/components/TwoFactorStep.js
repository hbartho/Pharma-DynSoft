import React, { useEffect, useRef, useState } from 'react';
import { ShieldCheck, ArrowLeft, Loader2, RefreshCw, AlertCircle } from 'lucide-react';
import { Button } from './ui/button';

// Étape « code SMS » de la connexion (admins / super admin quand la 2FA est activée)
export const TwoFactorStep = ({ challenge, onVerify, onResend, onBack }) => {
  const [digits, setDigits] = useState(Array(6).fill(''));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(45);
  const [hint, setHint] = useState(challenge.phone_hint);
  const [remember, setRemember] = useState(false);
  const rememberRef = useRef(false);
  const refs = useRef([]);

  const toggleRemember = (v) => {
    setRemember(v);
    rememberRef.current = v;
  };

  useEffect(() => {
    refs.current[0]?.focus();
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  const submit = async (code) => {
    if (code.length !== 6) return;
    setBusy(true);
    setError('');
    const res = await onVerify(code, rememberRef.current);
    setBusy(false);
    if (!res.success) {
      setError(res.message || 'Code incorrect');
      setDigits(Array(6).fill(''));
      refs.current[0]?.focus();
    }
  };

  const setAt = (i, v) => {
    const next = [...digits];
    next[i] = v;
    setDigits(next);
    const code = next.join('');
    if (v && i < 5) refs.current[i + 1]?.focus();
    if (code.length === 6 && next.every(Boolean)) submit(code);
  };

  const onKey = (i, e) => {
    if (e.key === 'Backspace' && !digits[i] && i > 0) refs.current[i - 1]?.focus();
    if (e.key === 'Enter') submit(digits.join(''));
  };

  const onPaste = (e) => {
    const text = (e.clipboardData.getData('text') || '').replace(/\D/g, '').slice(0, 6);
    if (text.length === 6) {
      e.preventDefault();
      setDigits(text.split(''));
      submit(text);
    }
  };

  const resend = async () => {
    setBusy(true);
    setError('');
    const res = await onResend();
    setBusy(false);
    if (res.success) {
      setCooldown(45);
      if (res.phone_hint) setHint(res.phone_hint);
      setDigits(Array(6).fill(''));
      refs.current[0]?.focus();
    } else {
      setError(res.message || 'Envoi impossible');
    }
  };

  return (
    <div data-testid="two-factor-step">
      <div className="flex items-center gap-3 mb-6">
        <div className="w-12 h-12 rounded-2xl bg-teal-100 flex items-center justify-center shrink-0">
          <ShieldCheck className="w-6 h-6 text-teal-700" />
        </div>
        <div>
          <h2 className="text-2xl font-extrabold text-slate-900 tracking-tight" style={{ fontFamily: 'Manrope, sans-serif' }}>Vérification en deux étapes</h2>
          <p className="text-sm text-slate-600">Un code à 6 chiffres a été envoyé par SMS au <span className="font-semibold" data-testid="two-factor-phone-hint">{hint}</span></p>
        </div>
      </div>

      <div className="flex justify-between gap-2" onPaste={onPaste}>
        {digits.map((d, i) => (
          <input
            key={i}
            ref={(el) => { refs.current[i] = el; }}
            inputMode="numeric"
            pattern="[0-9]*"
            maxLength={1}
            value={d}
            disabled={busy}
            onChange={(e) => setAt(i, e.target.value.replace(/\D/g, '').slice(-1))}
            onKeyDown={(e) => onKey(i, e)}
            className={`w-12 h-14 sm:w-14 sm:h-16 text-center text-2xl font-bold rounded-xl border-2 outline-none transition-colors ${
              error ? 'border-red-300 bg-red-50' : 'border-slate-200 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20'
            }`}
            aria-label={`Chiffre ${i + 1}`}
            data-testid={`two-factor-digit-${i}`}
          />
        ))}
      </div>

      {error && (
        <div role="alert" className="mt-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700" data-testid="two-factor-error">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <label className="mt-5 flex items-start gap-3 cursor-pointer select-none rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 hover:bg-slate-100 transition-colors" data-testid="two-factor-remember-label">
        <input
          type="checkbox"
          checked={remember}
          disabled={busy}
          onChange={(e) => toggleRemember(e.target.checked)}
          className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-teal-700"
          data-testid="two-factor-remember-device"
        />
        <span className="text-sm text-slate-700">
          <span className="font-semibold text-slate-900">Se souvenir de cet appareil 30 jours</span>
          <br />
          <span className="text-xs text-slate-500">Aucun code ne sera demandé sur cet appareil pendant 30 jours. À éviter sur un poste partagé.</span>
        </span>
      </label>

      <Button
        type="button"
        onClick={() => submit(digits.join(''))}
        disabled={busy || digits.join('').length !== 6}
        className="mt-4 w-full h-14 bg-teal-700 hover:bg-teal-800 text-white rounded-2xl text-lg font-semibold"
        data-testid="two-factor-submit"
      >
        {busy ? <Loader2 className="w-5 h-5 animate-spin" /> : 'Valider le code'}
      </Button>

      <div className="mt-5 flex items-center justify-between text-sm">
        <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-slate-600 hover:text-slate-900" data-testid="two-factor-back">
          <ArrowLeft className="w-4 h-4" /> Retour
        </button>
        <button
          type="button"
          onClick={resend}
          disabled={busy || cooldown > 0}
          className="inline-flex items-center gap-1.5 font-semibold text-teal-700 hover:text-teal-800 disabled:text-slate-400"
          data-testid="two-factor-resend"
        >
          <RefreshCw className="w-4 h-4" /> {cooldown > 0 ? `Renvoyer le code (${cooldown}s)` : 'Renvoyer le code'}
        </button>
      </div>
      <p className="mt-4 text-xs text-slate-500">Le code expire au bout de 5 minutes. Sans réception, vérifiez le numéro de téléphone enregistré sur votre compte.</p>
    </div>
  );
};
