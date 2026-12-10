import React from 'react';

export default function WellCutaway({ pipeRef, flowCanvasRef, corrosionCanvasRef }) {
  return (
    <div className="architectural-pipe" ref={pipeRef} aria-hidden="true">
      <div className="pipe-earth-collar" />
      <div className="cutaway-casing" />
      <div className="cutaway-tubing">
        <canvas ref={flowCanvasRef} className="oil-flow-canvas" />
      </div>
      <canvas ref={corrosionCanvasRef} className="corrosion-canvas" />
    </div>
  );
}
