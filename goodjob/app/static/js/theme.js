// Design tokens for the Tailwind CDN build. Load directly after the Tailwind script.
tailwind.config = {
  theme: {
    extend: {
      colors: {
        'primary': '#006948', 'on-primary': '#FFFFFF', 'primary-container': '#007A55',
        'secondary-container': '#C0EDD3', 'on-secondary-container': '#1E4631',
        'surface': '#E8EDF3', 'surface-container-lowest': '#F4F6F9', 'surface-container-low': '#F1F4F8',
        'surface-container': '#E3E8F0', 'surface-container-high': '#D7DEE9',
        'on-surface': '#0F172A', 'on-surface-variant': '#475569',
        'outline': '#64748B', 'outline-variant': '#CBD5E1',
        'warning': '#9B4500', 'warning-container': '#FDE68A', 'on-warning-container': '#451A03',
        'error': '#B91C1C', 'error-container': '#FEE2E2', 'on-error-container': '#7F1D1D',
      },
      borderRadius: { sm: '6px', DEFAULT: '8px', md: '10px', lg: '12px' },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'], mono: ['"Source Code Pro"', 'ui-monospace', 'monospace'] },
      fontSize: {
        'headline-lg': ['28px', { lineHeight: '36px', letterSpacing: '-0.4px', fontWeight: '600' }],
        'headline-lg-mobile': ['24px', { lineHeight: '32px', letterSpacing: '-0.25px', fontWeight: '600' }],
        'headline-md': ['20px', { lineHeight: '28px', letterSpacing: '-0.2px', fontWeight: '600' }],
        'headline-sm': ['16px', { lineHeight: '24px', letterSpacing: '-0.1px', fontWeight: '600' }],
        'title-md': ['15px', { lineHeight: '22px', fontWeight: '500' }],
        'body-md': ['14px', { lineHeight: '21px' }],
        'label-lg': ['14px', { lineHeight: '20px', fontWeight: '500' }],
        'label-md': ['12px', { lineHeight: '16px', letterSpacing: '0.1px', fontWeight: '500' }],
        'mono-sm': ['12px', { lineHeight: '16px' }],
      },
    },
  },
};
