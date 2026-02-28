import React from 'react';
import { use3DTilt } from '../hooks/use3DTilt';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

const AnimatedCard = ({
  title,
  value,
  change,
  changeLabel,
  icon: Icon,
  variant = 'default',
  className = '',
  children,
  enable3D = true,
  glowOnPositive = true,
}) => {
  const { ref, style, handlers, isHovered } = use3DTilt({
    maxTilt: 8,
    scale: 1.02,
  });

  const isPositive = change > 0;
  const isNegative = change < 0;

  const getVariantClasses = () => {
    switch (variant) {
      case 'positive':
        return 'border-emerald-500/20 bg-emerald-500/5';
      case 'negative':
        return 'border-rose-500/20 bg-rose-500/5';
      case 'neutral':
        return 'border-gray-500/20 bg-gray-500/5';
      default:
        return 'border-white/[0.08] bg-white/[0.03]';
    }
  };

  const getGlowClass = () => {
    if (!glowOnPositive) return '';
    if (isPositive) return 'glow-positive';
    if (isNegative) return 'glow-negative';
    return '';
  };

  const TrendIcon = isPositive ? TrendingUp : isNegative ? TrendingDown : Minus;

  return (
    <div
      ref={enable3D ? ref : null}
      style={enable3D ? style : {}}
      {...(enable3D ? handlers : {})}
      className={`
        relative overflow-hidden rounded-xl border backdrop-blur-sm
        transition-all duration-300 cubic-bezier(0.4, 0, 0.2, 1)
        hover:shadow-lg hover:shadow-black/20
        ${getVariantClasses()}
        ${getGlowClass()}
        ${className}
      `}
    >
      {/* Glare Effect */}
      {enable3D && isHovered && (
        <div
          className="pointer-events-none absolute inset-0 opacity-20"
          style={{
            background: `radial-gradient(circle at var(--glare-x) var(--glare-y), rgba(255,255,255,0.3) 0%, transparent 50%)`,
          }}
        />
      )}

      {/* Content */}
      <div className="relative z-10 p-6">
        {/* Header */}
        <div className="flex items-start justify-between mb-4">
          <div className="flex items-center gap-3">
            {Icon && (
              <div className={`
                p-2 rounded-lg transition-all duration-300 cubic-bezier(0.4, 0, 0.2, 1)
                group-hover:scale-110
                ${isPositive ? 'bg-emerald-500/20 text-emerald-400' : ''}
                ${isNegative ? 'bg-rose-500/20 text-rose-400' : ''}
                ${!isPositive && !isNegative ? 'bg-white/10 text-gray-400' : ''}
              `}>
                <Icon size={20} />
              </div>
            )}
            <span className="text-sm font-medium text-white/60">{title}</span>
          </div>
          {change !== undefined && change !== null && (
            <div className={`
              flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium
              ${isPositive ? 'bg-emerald-500/20 text-emerald-400' : ''}
              ${isNegative ? 'bg-rose-500/20 text-rose-400' : ''}
              ${!isPositive && !isNegative ? 'bg-gray-500/20 text-gray-400' : ''}
            `}>
              <TrendIcon size={12} />
              {isPositive ? '+' : ''}{change}%
            </div>
          )}
        </div>

        {/* Value */}
        {value !== undefined && value !== null && (
          <div className="text-3xl font-bold text-white mb-2">
            {value}
          </div>
        )}

        {/* Change Label */}
        {changeLabel && (
          <p className="text-sm text-white/40">{changeLabel}</p>
        )}

        {/* Custom Content */}
        {children}
      </div>

      {/* Bottom Gradient */}
      <div className="absolute bottom-0 left-0 right-0 h-1 bg-gradient-to-r from-transparent via-white/10 to-transparent" />
    </div>
  );
};

export default AnimatedCard;
