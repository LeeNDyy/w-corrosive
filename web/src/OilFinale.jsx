import React from 'react';

const QR_SLOTS = [
  {
    index: '01',
    title: 'Приложение',
    qrSrc: '/qr-app.jpg',
    href: 'https://w-nasos.duckdns.org/#home',
  },
  {
    index: '02',
    title: 'GitHub',
    qrSrc: '/qr-github.jpg',
    href: 'https://github.com/LeeNDyy/w-corrosive',
  },
  {
    index: '03',
    title: 'Telegram',
    qrSrc: '/qr-telegram.jpg',
    href: 'https://t.me/LeeNDyy8',
  },
];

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

        <div className="qr-finale-scroll">
          <div className="qr-finale-content" ref={qrContentRef}>
            <div className="finale-header">
              <h2>Прогноз НКТ</h2>
              <span>КОМАНДА W</span>
            </div>

            <div className="qr-grid">
              {QR_SLOTS.map(slot => (
                <article className="qr-slot" key={slot.index}>
                  <div className="qr-slot-top">
                    <h3>{slot.title}</h3>
                    <span>{slot.index}</span>
                  </div>
                  <a href={slot.href} target="_blank" rel="noopener noreferrer" className="qr-link">
                    <div className="qr-frame" aria-label={`QR-код ${slot.title}`}>
                      <img src={slot.qrSrc} alt={`QR-код: ${slot.title}`} className="qr-placeholder-svg" />
                    </div>
                  </a>
                </article>
              ))}
            </div>

            <div className="finale-mobile-back">
              <a className="btn stone-btn" href="#analysis">
                ↑ Вернуться к аналитике
              </a>
            </div>
          </div>
        </div>
      </div>

      <div id="finale-end" className="finale-end-anchor" aria-hidden="true" />
    </section>
  );
}
