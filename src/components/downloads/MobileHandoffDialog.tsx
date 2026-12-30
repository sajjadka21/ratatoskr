import { useEffect, useRef } from "react";
import { QRCodeSVG } from "qrcode.react";
import { X } from "lucide-react";
import { useI18n } from "../../i18n/I18n";
import { mobileHandoffUrl } from "../../utils/mobileHandoff";
import "./MobileHandoffDialog.css";

export function MobileHandoffDialog({ source, onClose }: { source: string; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t, dir } = useI18n();
  const payload = mobileHandoffUrl(source);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => { if (dialog.open) dialog.close(); };
  }, []);
  return <dialog ref={ref} className="mobile-handoff" dir={dir} aria-labelledby="handoff-title"
    // A close queued by an earlier mount (React re-runs effects in development)
    // arrives while the dialog is open again and must not dismiss it.
    onCancel={onClose} onClose={() => { if (!ref.current?.open) onClose(); }}>
    <button className="mobile-handoff__close" autoFocus type="button" onClick={onClose}
      aria-label={t("handoff.close")}><X size={20} /></button>
    <h2 id="handoff-title">{t("handoff.title")}</h2>
    {payload ? <>
      <p>{t("handoff.body")}</p>
      <div className="mobile-handoff__qr"><QRCodeSVG value={payload} size={256} level="M" marginSize={4}
        title={t("handoff.qrTitle")} /></div>
      <p className="mobile-handoff__privacy">{t("handoff.privacy")}</p>
    </> : <p role="alert">{t("handoff.invalid")}</p>}
  </dialog>;
}
