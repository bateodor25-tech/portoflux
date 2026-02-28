import React from 'react';
import { useCountUp, useFormatCurrency, useFormatPercentage } from '../hooks/useCountUp';

const AnimatedNumber = ({
  value,
  format = 'number',
  prefix = '',
  suffix = '',
  decimals = format === 'currency' ? 2 : 0,
  duration = 1500,
  className = '',
  triggerOnView = true,
}) => {
  const { count, elementRef } = useCountUp(value, {
    duration,
    decimals,
    triggerOnView,
  });

  const formatNumber = (num) => {
    switch (format) {
      case 'currency':
        return new Intl.NumberFormat('en-US', {
          style: 'currency',
          currency: 'USD',
          minimumFractionDigits: decimals,
          maximumFractionDigits: decimals,
        }).format(num);
      case 'percentage':
        return `${num.toFixed(decimals)}%`;
      case 'compact':
        return new Intl.NumberFormat('en-US', {
          notation: 'compact',
          maximumFractionDigits: 1,
        }).format(num);
      default:
        return num.toLocaleString('en-US', {
          minimumFractionDigits: decimals,
          maximumFractionDigits: decimals,
        });
    }
  };

  return (
    <span ref={elementRef} className={`count-up ${className}`}>
      {prefix}{formatNumber(count)}{suffix}
    </span>
  );
};

export default AnimatedNumber;
