/** Shared stroke icons (20px, currentColor) — Material-symbols style. */

type P = { className?: string };

function Svg({ className = "h-5 w-5", children }: P & { children: React.ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export const IconHome = ({ className }: P) => (
  <Svg className={className}>
    <path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z" />
  </Svg>
);

export const IconFactory = ({ className }: P) => (
  <Svg className={className}>
    <path d="M3 21V8l5 3V8l5 3V8l5 3v10M3 21h18M7.5 17h.01M12 17h.01M16.5 17h.01" />
  </Svg>
);

export const IconFlag = ({ className }: P) => (
  <Svg className={className}>
    <path d="M5 21V4m0 0c4-2 7 2 12 0v9c-5 2-8-2-12 0" />
  </Svg>
);

export const IconDoc = ({ className }: P) => (
  <Svg className={className}>
    <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
    <path d="M14 3v5h5M9 13h6M9 17h4" />
  </Svg>
);

export const IconBook = ({ className }: P) => (
  <Svg className={className}>
    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4a1 1 0 0 0-1-1H6.5A2.5 2.5 0 0 0 4 5.5z" />
    <path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5" />
  </Svg>
);

export const IconShield = ({ className }: P) => (
  <Svg className={className}>
    <path d="M12 3 5 6v5c0 4.4 3 8.4 7 10 4-1.6 7-5.6 7-10V6z" />
    <path d="m9.5 12 2 2 3.5-3.5" />
  </Svg>
);

export const IconSearch = ({ className }: P) => (
  <Svg className={className}>
    <circle cx="11" cy="11" r="7" />
    <path d="m20 20-3.5-3.5" />
  </Svg>
);

export const IconUpload = ({ className }: P) => (
  <Svg className={className}>
    <path d="M12 16V4m0 0L8 8m4-4 4 4" />
    <path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
  </Svg>
);

export const IconChart = ({ className }: P) => (
  <Svg className={className}>
    <path d="M4 20h16M6 20v-6m5 6V9m5 11v-9" />
  </Svg>
);

export const IconClock = ({ className }: P) => (
  <Svg className={className}>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </Svg>
);

export const IconGauge = ({ className }: P) => (
  <Svg className={className}>
    <path d="M4 14a8 8 0 1 1 16 0" />
    <path d="m12 14 4-4" />
  </Svg>
);

export const IconBot = ({ className }: P) => (
  <Svg className={className}>
    <rect x="5" y="8" width="14" height="10" rx="3" />
    <path d="M12 8V5M9 5h6M9.5 13h.01M14.5 13h.01M10 16.5h4" />
  </Svg>
);

export const IconMenu = ({ className }: P) => (
  <Svg className={className}>
    <path d="M4 6h16M4 12h16M4 18h16" />
  </Svg>
);

export const IconArrowLeft = ({ className }: P) => (
  <Svg className={className}>
    <path d="M19 12H5m0 0 6-6m-6 6 6 6" />
  </Svg>
);

export const IconCheck = ({ className }: P) => (
  <Svg className={className}>
    <path d="m5 13 4 4L19 7" />
  </Svg>
);

export const IconEye = ({ className }: P) => (
  <Svg className={className}>
    <path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z" />
    <circle cx="12" cy="12" r="2.6" />
  </Svg>
);
