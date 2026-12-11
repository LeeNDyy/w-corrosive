import React, { useId, useState } from 'react';

export default function SmoothDisclosure({ title, children, defaultOpen = false, className = '' }) {
  const [open, setOpen] = useState(defaultOpen);
  const panelId = useId();

  return (
    <div className={`method-details${className ? ` ${className}` : ''}`} data-open={open}>
      <button
        type="button"
        className="disclosure-trigger"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(prev => !prev)}
      >
        <svg
          className="disclosure-chevron"
          width="14"
          height="14"
          viewBox="0 0 14 14"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M5 3.25L8.75 7L5 10.75"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span>{title}</span>
      </button>

      <div
        id={panelId}
        className="disclosure-panel"
        aria-hidden={!open}
      >
        <div className="disclosure-inner">
          <div className="disclosure-body">{children}</div>
        </div>
      </div>
    </div>
  );
}
