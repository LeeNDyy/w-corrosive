import React from 'react';

export default function SurfaceRig({ rigRefs }) {
  const bind = key => el => {
    rigRefs.current[key] = el;
  };

  return (
    <section
      className="hero"
      id="home"
      tabIndex={-1}
      aria-label="Устье скважины, установка, команда и сигнал тревоги"
    >
      <div className="sky-emblem-layer" aria-hidden="true">
        <svg className="sky-w-svg" viewBox="0 0 1600 624" preserveAspectRatio="xMidYMax meet">
          <defs>
            <linearGradient id="skyWFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#0a0a0c" stopOpacity="0.58" />
              <stop offset="52%" stopColor="#141210" stopOpacity="0.44" />
              <stop offset="85%" stopColor="#221c16" stopOpacity="0.20" />
              <stop offset="100%" stopColor="#2a2119" stopOpacity="0.0" />
            </linearGradient>
            <linearGradient id="skyWInnerSheen" x1="0" y1="0.1" x2="1" y2="0.85">
              <stop offset="0%" stopColor="#8b949e" stopOpacity="0.09" />
              <stop offset="45%" stopColor="#1a1714" stopOpacity="0.0" />
              <stop offset="84%" stopColor="#e5b473" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#f0c482" stopOpacity="0.36" />
            </linearGradient>
            <linearGradient id="skyWRim" x1="0" y1="0" x2="1" y2="0.55">
              <stop offset="0%" stopColor="#aeb8c4" stopOpacity="0.28" />
              <stop offset="36%" stopColor="#d6cbb8" stopOpacity="0.18" />
              <stop offset="72%" stopColor="#dfa965" stopOpacity="0.56" />
              <stop offset="100%" stopColor="#f3c682" stopOpacity="0.84" />
            </linearGradient>
            <linearGradient ref={bind('skyWGlint')} id="skyWGlint" x1="-0.3" y1="0" x2="0.1" y2="0.2">
              <stop offset="0%" stopColor="#f5ce90" stopOpacity="0" />
              <stop offset="50%" stopColor="#f5ce90" stopOpacity="0.72" />
              <stop offset="100%" stopColor="#f5ce90" stopOpacity="0" />
            </linearGradient>
          </defs>
          <g>
            <path
              d="M 56 38 L 244 38 L 484 486 L 692 126 L 800 126 L 908 126 L 1116 486 L 1356 38 L 1544 38 L 1222 622 L 1030 622 L 800 264 L 570 622 L 378 622 Z"
              fill="url(#skyWFill)"
            />
            <path
              d="M 56 38 L 244 38 L 484 486 L 692 126 L 800 126 L 908 126 L 1116 486 L 1356 38 L 1544 38 L 1222 622 L 1030 622 L 800 264 L 570 622 L 378 622 Z"
              fill="url(#skyWInnerSheen)"
            />
            <path
              d="M 56 38 L 244 38 L 484 486 L 692 126 L 800 126 L 908 126 L 1116 486 L 1356 38 L 1544 38 L 1222 622 L 1030 622 L 800 264 L 570 622 L 378 622 Z"
              fill="none"
              stroke="url(#skyWRim)"
              strokeWidth="2.1"
            />
            <path
              d="M 56 38 L 244 38 L 484 486 L 692 126 L 800 126 L 908 126 L 1116 486 L 1356 38 L 1544 38 L 1222 622 L 1030 622 L 800 264 L 570 622 L 378 622 Z"
              fill="none"
              stroke="url(#skyWGlint)"
              strokeWidth="3.2"
              opacity="0.88"
            />
          </g>
        </svg>
      </div>

      <div className="surface-rig-layer" aria-hidden="true">
        <svg className="rig-svg" viewBox="0 0 640 280">
          <defs>
            <linearGradient id="rigSteel" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#171916" />
              <stop offset="30%" stopColor="#2e322d" />
              <stop offset="72%" stopColor="#1a1c19" />
              <stop offset="94%" stopColor="#5e503d" />
              <stop offset="100%" stopColor="#26231d" />
            </linearGradient>
            <linearGradient id="beamSteel" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6e6a60" />
              <stop offset="22%" stopColor="#2c2f2b" />
              <stop offset="82%" stopColor="#151714" />
              <stop offset="100%" stopColor="#0d0e0c" />
            </linearGradient>
            <linearGradient id="padConcrete" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#433d34" />
              <stop offset="35%" stopColor="#28251f" />
              <stop offset="100%" stopColor="#14120f" />
            </linearGradient>
            <linearGradient id="rodChrome" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#4e524d" />
              <stop offset="38%" stopColor="#d4dad3" />
              <stop offset="75%" stopColor="#5f635e" />
              <stop offset="100%" stopColor="#d9ab68" />
            </linearGradient>
            <linearGradient id="workerGearRight" x1="0" y1="0" x2="1" y2="0.4">
              <stop offset="0%" stopColor="#151614" />
              <stop offset="62%" stopColor="#252420" />
              <stop offset="100%" stopColor="#4c3e2e" />
            </linearGradient>
            <linearGradient id="workerGearLeft" x1="0" y1="0" x2="1" y2="0.35">
              <stop offset="0%" stopColor="#141614" />
              <stop offset="60%" stopColor="#242522" />
              <stop offset="100%" stopColor="#534431" />
            </linearGradient>
            <linearGradient id="hardHat" x1="0" y1="0" x2="1" y2="0.7">
              <stop offset="0%" stopColor="#7c633f" />
              <stop offset="48%" stopColor="#cfa05d" />
              <stop offset="100%" stopColor="#f2cb8b" />
            </linearGradient>
            <linearGradient id="hardHatEng" x1="0" y1="0" x2="1" y2="0.7">
              <stop offset="0%" stopColor="#5d6368" />
              <stop offset="52%" stopColor="#aeb4b8" />
              <stop offset="100%" stopColor="#ecd4ad" />
            </linearGradient>
            <radialGradient id="groundShadow" cx="0.5" cy="0.5" r="0.5">
              <stop offset="0%" stopColor="#070605" stopOpacity="0.88" />
              <stop offset="68%" stopColor="#070605" stopOpacity="0.42" />
              <stop offset="100%" stopColor="#070605" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="redAlertGlow" cx="0.5" cy="0.5" r="0.5">
              <stop offset="0%" stopColor="#ff4936" stopOpacity="0.92" />
              <stop offset="42%" stopColor="#e83d2a" stopOpacity="0.34" />
              <stop offset="100%" stopColor="#e83d2a" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="lampGlow" cx="0.5" cy="0.5" r="0.5">
              <stop offset="0%" stopColor="#ffcf82" stopOpacity="1" />
              <stop offset="45%" stopColor="#d99748" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#d99748" stopOpacity="0" />
            </radialGradient>
          </defs>

          <ellipse cx="272" cy="238" rx="146" ry="8.5" fill="url(#groundShadow)" />
          <ellipse cx="102" cy="238" rx="34" ry="5.5" fill="url(#groundShadow)" />
          <ellipse cx="430" cy="238" rx="34" ry="6" fill="url(#groundShadow)" />
          <path d="M 134 232 L 382 232 L 386 238 L 130 238 Z" fill="url(#padConcrete)" stroke="#595043" strokeWidth="0.8" />
          <rect x="138" y="230" width="240" height="2.4" rx="1" fill="#524a3e" opacity="0.65" />

          {/* DIEGETIC RED ALERT MONITOR */}
          <g>
            <path d="M 142 231 Q 152 228 160 225" fill="none" stroke="#3c3a34" strokeWidth="1.6" />
            <rect x="139" y="176" width="4.4" height="56" rx="1" fill="url(#rigSteel)" stroke="#554e42" strokeWidth="0.7" />
            <rect x="134" y="229" width="14" height="4" rx="1" fill="#2c2e2a" />
            <circle ref={bind('alertHalo')} cx="141" cy="166" r="28" fill="url(#redAlertGlow)" opacity="0.75" />
            <rect x="125" y="151" width="32" height="25" rx="3" fill="#141412" stroke="#6c5947" strokeWidth="1.2" />
            <rect x="128" y="154" width="26" height="19" rx="1.6" fill="#1d0d0b" stroke="#4f221c" strokeWidth="0.7" />
            <g ref={bind('alertIcon')}>
              <path d="M 141 156.5 L 148.8 170.5 L 133.2 170.5 Z" fill="rgb(232 64 46 / .22)" stroke="#ff523e" strokeWidth="1.4" strokeLinejoin="round" />
              <line x1="141" y1="160.2" x2="141" y2="165.4" stroke="#ff6654" strokeWidth="1.8" strokeLinecap="round" />
              <circle cx="141" cy="168.1" r="1.15" fill="#ff7666" />
            </g>
            <circle ref={bind('alertLed')} cx="152" cy="153" r="1.3" fill="#ff4936" />
          </g>

          {/* WORKER 2 (Left Engineer) */}
          <g strokeLinecap="round" strokeLinejoin="round">
            <path d="M 98 197 L 94 217 L 92 236" fill="none" stroke="#141513" strokeWidth="8.2" />
            <path d="M 88 236 L 98 236" stroke="#10110f" strokeWidth="5.2" />
            <path d="M 104 197 L 108 217 L 111 236" fill="none" stroke="#1e201d" strokeWidth="8.6" />
            <path d="M 104 197 L 108 217 L 111 236" fill="none" stroke="#62533e" strokeWidth="1.1" opacity="0.6" />
            <path d="M 107 236 L 118 236" stroke="#121311" strokeWidth="5.4" />
            <path d="M 106 164 L 116 174 L 125 168" fill="none" stroke="#161715" strokeWidth="5.8" />
            <path d="M 93 162 L 109 162 L 108 198 L 94 198 Z" fill="url(#workerGearLeft)" stroke="#5f503c" strokeWidth="0.9" />
            <line x1="95" y1="176" x2="108" y2="176" stroke="#d9ab68" strokeWidth="2" opacity="0.72" />
            <line x1="95" y1="184" x2="108" y2="184" stroke="#d9ab68" strokeWidth="2" opacity="0.72" />
            <g ref={bind('engHead')} transform="translate(102 150)">
              <circle cx="1" cy="2" r="6.8" fill="#23201d" />
              <path ref={bind('engAlertRim')} d="M 6.2 0 Q 8.6 3.2 6.2 5.4" fill="none" stroke="#ff5e4b" strokeWidth="1.4" opacity="0.85" />
              <path d="M -7 0 C -7 -8 7.5 -8 8.5 0 Z" fill="url(#hardHatEng)" stroke="#f0d9b2" strokeWidth="0.7" />
              <path d="M -7.5 0.6 L 11.5 0.6" stroke="#d9ab68" strokeWidth="2.1" />
            </g>
            <path d="M 101 165 L 112 177 L 124 169" fill="none" stroke="#262724" strokeWidth="6.4" />
            <path d="M 101 165 L 112 177 L 124 169" fill="none" stroke="#857053" strokeWidth="1" opacity="0.68" />
          </g>

          {/* PUMPJACK + LIVE ROTATING MOTOR DRIVE PULLEY */}
          <rect x="164" y="206" width="50" height="26" rx="2.5" fill="url(#rigSteel)" stroke="#4f493e" strokeWidth="0.9" />
          <rect x="172" y="196" width="30" height="12" rx="2" fill="#212420" stroke="#4c473d" strokeWidth="0.8" />
          {/* Rotating electric drive sheave */}
          <g ref={bind('motorPulley')} transform="translate(173 219)">
            <circle cx="0" cy="0" r="6.2" fill="#171916" stroke="#7c7361" strokeWidth="1.1" />
            <line x1="-5" y1="0" x2="5" y2="0" stroke="#a6977d" strokeWidth="1" />
            <line x1="0" y1="-5" x2="0" y2="5" stroke="#a6977d" strokeWidth="1" />
            <circle cx="0" cy="0" r="1.8" fill="#d9ab68" />
          </g>
          <circle ref={bind('statusLampGlow')} cx="207" cy="214" r="7.5" fill="url(#lampGlow)" />
          <circle cx="207" cy="214" r="2.1" fill="#ffd995" />

          <g ref={bind('crankGroup')} transform="translate(186 204)">
            <path d="M -30 -5 A 31 31 0 0 0 -30 5 L -16 14 A 20 20 0 0 1 -16 -14 Z" fill="#191b18" stroke="#635644" strokeWidth="1" />
            <rect x="-24" y="-4" width="48" height="8" rx="4" fill="url(#beamSteel)" stroke="#554e42" strokeWidth="0.8" />
            <circle cx="0" cy="0" r="6" fill="#2b2e2a" stroke="#7d776a" strokeWidth="1" />
            <circle cx="21" cy="0" r="3.4" fill="#d9ab68" />
          </g>

          <g strokeLinecap="round" strokeLinejoin="round">
            <path d="M 218 232 L 241 124 L 247 124 L 272 232" fill="none" stroke="url(#rigSteel)" strokeWidth="6.6" />
            <path d="M 218 232 L 241 124 L 247 124 L 272 232" fill="none" stroke="#6a6052" strokeWidth="0.95" opacity="0.65" />
            <line x1="227" y1="194" x2="262" y2="194" stroke="#2d302b" strokeWidth="3.2" />
            <line x1="232" y1="163" x2="256" y2="163" stroke="#2d302b" strokeWidth="2.6" />
            <line x1="227" y1="194" x2="256" y2="163" stroke="#242723" strokeWidth="2" />
            <line x1="262" y1="194" x2="232" y2="163" stroke="#242723" strokeWidth="2" />
            <rect x="235" y="119" width="18" height="10" rx="2" fill="#282b26" stroke="#857a67" strokeWidth="0.9" />
          </g>

          <line ref={bind('pitmanArm')} x1="207" y1="204" x2="180" y2="124" stroke="#3c3f39" strokeWidth="4.2" strokeLinecap="round" />
          <line ref={bind('pitmanArmRim')} x1="207" y1="204" x2="180" y2="124" stroke="#8d7c63" strokeWidth="0.9" strokeLinecap="round" opacity="0.6" />
          <line ref={bind('bridleCable')} x1="320" y1="124" x2="320" y2="168" stroke="#a6aba3" strokeWidth="1.9" />
          <rect ref={bind('carrierBar')} x="312" y="166" width="16" height="5" rx="1.5" fill="#3a3d38" stroke="#a89b82" strokeWidth="0.8" />
          <line ref={bind('polishedRod')} x1="320" y1="170" x2="320" y2="236" stroke="url(#rodChrome)" strokeWidth="4.6" />

          <g ref={bind('walkingBeam')} transform="translate(244 124)">
            <rect x="-68" y="-6.5" width="144" height="13" rx="2.5" fill="url(#beamSteel)" stroke="#6c6558" strokeWidth="0.9" />
            <line x1="-65" y1="-3" x2="72" y2="-3" stroke="#9e998c" strokeWidth="0.8" opacity="0.45" />
            <circle cx="-64" cy="0" r="3.6" fill="#20221f" stroke="#a6977d" strokeWidth="1" />
            <circle cx="0" cy="0" r="4.5" fill="#181a17" stroke="#d9ab68" strokeWidth="1.1" />
            <path d="M 62 -20 L 73 -24 A 76 76 0 0 1 73 28 L 62 22 L 58 7 L 58 -7 Z" fill="url(#rigSteel)" stroke="#8b7d66" strokeWidth="1.1" />
            <path d="M 73 -22 A 76 76 0 0 1 73 26" fill="none" stroke="#d9ab68" strokeWidth="1.5" opacity="0.76" />
          </g>

          <g>
            <path d="M 304 206 L 284 206 Q 278 206 278 212 L 278 232" fill="none" stroke="url(#rigSteel)" strokeWidth="7.5" strokeLinecap="round" />
            <path d="M 304 206 L 284 206 Q 278 206 278 212 L 278 232" fill="none" stroke="#7d7260" strokeWidth="0.9" opacity="0.55" />
            <circle cx="290" cy="197" r="6" fill="none" stroke="#857862" strokeWidth="1.5" />
            <line x1="290" y1="197" x2="290" y2="205" stroke="#5f584c" strokeWidth="2" />
            <rect x="307" y="196" width="26" height="36" rx="1.5" fill="url(#rigSteel)" stroke="#6b6356" strokeWidth="0.9" />
            <rect x="301" y="222" width="38" height="9" rx="1.5" fill="url(#beamSteel)" stroke="#857863" strokeWidth="0.9" />
            <rect x="303" y="191" width="34" height="6.5" rx="1.5" fill="url(#beamSteel)" stroke="#8e826d" strokeWidth="0.9" />
            <rect x="311" y="182" width="18" height="10" rx="1.5" fill="#232622" stroke="#998b73" strokeWidth="0.9" />
            {/* Subtle pressure-vapor wisps rising from stuffing box on upstroke */}
            <g ref={bind('vaporWisp')} opacity="0.35">
              <path d="M 317 181 Q 312 173 317 166" fill="none" stroke="#e4d8c0" strokeWidth="1.6" strokeLinecap="round" opacity="0.55" />
              <path d="M 323 181 Q 328 172 322 164" fill="none" stroke="#d9ab68" strokeWidth="1.3" strokeLinecap="round" opacity="0.45" />
            </g>
            <line x1="333" y1="205" x2="345" y2="205" stroke="#5c564b" strokeWidth="2.4" />
            <circle cx="347" cy="196" r="7.5" fill="#171612" stroke="#b69d74" strokeWidth="1.2" />
            <circle cx="347" cy="196" r="5.5" fill="#23201a" />
            <line ref={bind('gaugeNeedle')} x1="347" y1="196" x2="351" y2="193" stroke="#e9be7f" strokeWidth="1.35" strokeLinecap="round" />
            <circle cx="347" cy="196" r="1.4" fill="#d9ab68" />
          </g>

          {/* LEVER + WORKER 1 (Right Operator) */}
          <g>
            <path d="M 358 232 L 364 198 L 369 198 L 375 232 Z" fill="url(#rigSteel)" stroke="#625849" strokeWidth="0.9" />
            <line ref={bind('leverLinkRod')} x1="362" y1="201" x2="334" y2="213" stroke="#7d776a" strokeWidth="2.5" strokeLinecap="round" />
            <line ref={bind('pumpLever')} x1="366" y1="198" x2="404" y2="176" stroke="#363934" strokeWidth="4.4" strokeLinecap="round" />
            <line ref={bind('pumpLeverRim')} x1="366" y1="198" x2="404" y2="176" stroke="#c9a570" strokeWidth="1.15" strokeLinecap="round" opacity="0.78" />
            <circle ref={bind('pumpGrip')} cx="404" cy="176" r="4.2" fill="#d9ab68" stroke="#181916" strokeWidth="1.1" />
            <circle cx="366" cy="198" r="4" fill="#222521" stroke="#c2a372" strokeWidth="1" />
          </g>

          <g strokeLinecap="round" strokeLinejoin="round">
            <path ref={bind('workerBackLeg')} d="M 436 196 L 444 216 L 448 236" fill="none" stroke="#141513" strokeWidth="8.2" />
            <path d="M 442 236 L 454 236" stroke="#10110f" strokeWidth="5.2" />
            <path ref={bind('workerFrontLeg')} d="M 429 196 L 424 216 L 422 236" fill="none" stroke="#1e201d" strokeWidth="8.6" />
            <path ref={bind('workerFrontLegRim')} d="M 429 196 L 424 216 L 422 236" fill="none" stroke="#62533e" strokeWidth="1.1" opacity="0.6" />
            <path d="M 413 236 L 426 236" stroke="#121311" strokeWidth="5.4" />
            <path ref={bind('workerBackArm')} d="M 431 167 L 415 178 L 404 176" fill="none" stroke="#161715" strokeWidth="5.8" />
            <path ref={bind('workerTorso')} d="M 423 163 L 439 166 L 440 198 L 424 198 Z" fill="url(#workerGearRight)" stroke="#5f503c" strokeWidth="0.9" />
            <line ref={bind('workerStripe')} x1="425" y1="177" x2="439" y2="179" stroke="#d9ab68" strokeWidth="2.1" opacity="0.78" />
            <line ref={bind('workerStripe2')} x1="425" y1="185" x2="439" y2="187" stroke="#d9ab68" strokeWidth="2.1" opacity="0.78" />
            <g ref={bind('workerHead')} transform="translate(427 151)">
              <circle cx="0" cy="2" r="6.8" fill="#23201d" />
              <path d="M -8 0 C -8 -8 7.5 -8 8 0 Z" fill="url(#hardHat)" stroke="#f0ce91" strokeWidth="0.7" />
              <path d="M -11 0.6 L 8.5 0.6" stroke="#d9ab68" strokeWidth="2.1" />
            </g>
            <path ref={bind('workerFrontArm')} d="M 427 167 L 413 181 L 404 176" fill="none" stroke="#262724" strokeWidth="6.4" />
            <path ref={bind('workerFrontArmRim')} d="M 427 167 L 413 181 L 404 176" fill="none" stroke="#857053" strokeWidth="1" opacity="0.68" />
            <circle ref={bind('workerHand')} cx="404" cy="176" r="3.4" fill="#3a332b" stroke="#a68a60" strokeWidth="0.8" />
          </g>
        </svg>
      </div>
    </section>
  );
}
