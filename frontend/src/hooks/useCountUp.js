import { useEffect, useState, useRef } from 'react';

/**
 * Hook for animating number counting
 * @param {number} end - Target number
 * @param {Object} options - Configuration options
 * @returns {number} Current animated value
 */
export const useCountUp = (end, options = {}) => {
  const {
    duration = 2000,
    decimals = 0,
    startOnMount = false,
    triggerOnView = true,
  } = options;

  const [count, setCount] = useState(0);
  const [isAnimating, setIsAnimating] = useState(false);
  const elementRef = useRef(null);
  const hasTriggered = useRef(false);

  const startAnimation = () => {
    if (isAnimating || hasTriggered.current) return;
    
    // Check for reduced motion preference
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      setCount(end);
      hasTriggered.current = true;
      return;
    }

    setIsAnimating(true);
    hasTriggered.current = true;

    const startTime = performance.now();
    const startValue = 0;

    const animate = (currentTime) => {
      const elapsed = currentTime - startTime;
      const progress = Math.min(elapsed / duration, 1);
      
      // Easing function (ease-out-expo)
      const easeOutExpo = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      
      const currentValue = startValue + (end - startValue) * easeOutExpo;
      setCount(currentValue);

      if (progress < 1) {
        requestAnimationFrame(animate);
      } else {
        setIsAnimating(false);
        setCount(end);
      }
    };

    requestAnimationFrame(animate);
  };

  useEffect(() => {
    if (startOnMount) {
      startAnimation();
    }
  }, [startOnMount, end]);

  useEffect(() => {
    if (!triggerOnView) return;

    const element = elementRef.current;
    if (!element) return;

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          startAnimation();
          observer.unobserve(element);
        }
      },
      { threshold: 0.5 }
    );

    observer.observe(element);

    return () => observer.disconnect();
  }, [triggerOnView, end]);

  const formattedCount = Number(count.toFixed(decimals));

  return { count: formattedCount, elementRef, startAnimation, isAnimating };
};

/**
 * Hook for formatting currency
 * @param {number} value - Number to format
 * @param {Object} options - Intl.NumberFormat options
 * @returns {string} Formatted currency string
 */
export const useFormatCurrency = (value, options = {}) => {
  const formatter = new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
    ...options,
  });

  return formatter.format(value);
};

/**
 * Hook for formatting percentage
 * @param {number} value - Number to format
 * @param {Object} options - Intl.NumberFormat options
 * @returns {string} Formatted percentage string
 */
export const useFormatPercentage = (value, options = {}) => {
  const formatter = new Intl.NumberFormat('en-US', {
    style: 'percent',
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    ...options,
  });

  return formatter.format(value / 100);
};

export default useCountUp;
