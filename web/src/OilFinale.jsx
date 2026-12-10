import React from 'react';

// Перед защитой достаточно подставить реальные картинки QR-кодов в `qrSrc` (например, '/qr-github.svg')
// и при желании кликабельные ссылки в `href`.
const QR_SLOTS = [
  {
    index: '01',
    title: 'GitHub',
    qrSrc: null,
    href: null,
    pattern: [
      [54, 16, 8, 8], [70, 16, 10, 8], [54, 30, 8, 12], [68, 32, 8, 8],
      [16, 56, 8, 8], [32, 54, 10, 8], [50, 52, 20, 20, true], [78, 56, 8, 10],
      [94, 54, 12, 8], [62, 82, 8, 8], [76, 80, 10, 8], [94, 78, 12, 10],
      [54, 96, 12, 10], [74, 98, 8, 8], [90, 96, 16, 12],
    ],
  },
  {
    index: '02',
    title: 'Сайт проекта',
    qrSrc: null,
    href: null,
    pattern: [
      [54, 16, 10, 8], [72, 16, 8, 12], [58, 32, 8, 8], [72, 34, 10, 8],
      [18, 56, 12, 8], [38, 54, 6, 10], [50, 52, 20, 20, true], [80, 54, 10, 10],
      [96, 58, 8, 12], [54, 80, 8, 10], [68, 84, 12, 8], [88, 78, 10, 10],
      [54, 98, 10, 8], [72, 98, 12, 8], [92, 96, 14, 14],
    ],
  },
  {
    index: '03',
    title: 'Telegram',
    qrSrc: null,
    href: null,
    pattern: [
      [56, 18, 8, 10], [72, 16, 10, 8], [52, 34, 12, 8], [70, 32, 8, 12],
      [16, 58, 10, 8], [34, 54, 8, 8], [50, 52, 20, 20, true], [78, 52, 12, 8],
      [96, 56, 8, 10], [56, 78, 10, 10], [74, 82, 8, 12], [90, 80, 14, 8],
      [64, 102, 12, 6], [92, 100, 14, 12],
    ],
  },
];

function QrPlaceholder({ pattern }) {
  return (
    <svg className="qr-placeholder-svg" viewBox="0 0 120 120" fill="#12110e" aria-hidden="true">
      <path d="M12 12h30v30H12zM18 18v18h18V18zM23 23h8v8h-8z" />
      <path d="M78 12h30v30H78zM84 18v18h18V18zM89 23h8v8h-8z" />
      <path d="M12 78h30v30H12zM18 84v18h18V84zM23 89h8v8h-8z" />
      {pattern.map(([x, y, w, h, center], idx) =>
        center ? (
          <g key={idx}>
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              fill="none"
              stroke="#12110e"
              strokeWidth="2.4"
              strokeDasharray="4 3"
            />
            <text
              x="60"
              y="66"
              textAnchor="middle"
              fontSize="10"
              fontFamily="JetBrains Mono, monospace"
              fontWeight="600"
            >
              QR
            </text>
          </g>
        ) : (
          <rect key={idx} x={x} y={y} width={w} height={h} />
        ),
      )}
    </svg>
  );
}

export default function OilFinale({ finaleTrackRef, finaleStickyRef, finaleCanvasRef, qrContentRef }) {
  return (
    <section
      className="finale-track"
      id="finale"
      ref={finaleTrackRef}
      tabIndex={-1}
      aria-label="Финальный переход по скроллу: прорыв трубы и QR-коды команды"
    >
      <div className="finale-sticky" ref={finaleStickyRef} data-qr-ready="false">
        <canvas ref={finaleCanvasRef} className="finale-canvas" aria-hidden="true" />

        <div className="qr-finale-content" ref={qrContentRef}>
          <div className="finale-header">
            <h2>Прогноз НКТ</h2>
            <span>КОМАНДА W</span>
          </div>

          <div className="qr-grid">
            {QR_SLOTS.map(slot => {
              const frame = (
                <div className="qr-frame" aria-label={`QR-код ${slot.title}`}>
                  {slot.qrSrc ? (
                    <img src={slot.qrSrc} alt={`QR-код: ${slot.title}`} className="qr-placeholder-svg" />
                  ) : (
                    <QrPlaceholder pattern={slot.pattern} />
                  )}
                </div>
              );

              return (
                <article className="qr-slot" key={slot.index}>
                  <div className="qr-slot-top">
                    <h3>{slot.title}</h3>
                    <span>{slot.index}</span>
                  </div>
                  {slot.href ? (
                    <a href={slot.href} target="_blank" rel="noreferrer" className="qr-link">
                      {frame}
                    </a>
                  ) : (
                    frame
                  )}
                </article>
              );
            })}
          </div>
        </div>
      </div>

      {/* Якорь в самом низу трека — переход по «Финал» сразу раскрывает взрыв и слайд с QR */}
      <div id="finale-end" className="finale-end-anchor" aria-hidden="true" />
    </section>
  );
}
