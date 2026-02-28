import { useEffect, useRef, useState } from 'react';

/**
 * Hook for revealing elements on scroll
 * @param {Object} options - Configuration options
 * @param {number} options.threshold - Trigger point (0-1)
 * @param {string} options.rootMargin - Margin around root
 * @param {boolean} options.triggerOnce - Only trigger once
 * @returns {Object} ref and isVisible state
 */
export const useScrollReveal = (options = {}) => {
  const { 
    threshold = 0.1, 
    rootMargin = '0px 0px -50px 0px',
    triggerOnce = true 
  } = options;
  
  const ref = useRef(null);
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    // Check for reduced motion preference
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      setIsVisible(true);
      return;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setIsVisible(true);
          if (triggerOnce) {
            observer.unobserve(element);
          }
        } else if (!triggerOnce) {
          setIsVisible(false);
        }
      },
      { threshold, rootMargin }
    );

    observer.observe(element);

    return () => {
      observer.disconnect();
    };
  }, [threshold, rootMargin, triggerOnce]);

  return { ref, isVisible };
};

/**
 * Hook for staggered animations on multiple children
 * @param {number} count - Number of children
 * @param {Object} options - Configuration options
 * @returns {Object} containerRef and visibleItems array
 */
export const useStaggerReveal = (count, options = {}) => {
  const { staggerDelay = 100, ...revealOptions } = options;
  const { ref: containerRef, isVisible } = useScrollReveal(revealOptions);
  const [visibleItems, setVisibleItems] = useState(Array(count).fill(false));

  useEffect(() => {
    if (!isVisible) {
      setVisibleItems(Array(count).fill(false));
      return;
    }

    // Check for reduced motion preference
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      setVisibleItems(Array(count).fill(true));
      return;
    }

    // Stagger the reveals
    const timeouts = [];
    for (let i = 0; i < count; i++) {
      const timeout = setTimeout(() => {
        setVisibleItems(prev => {
          const next = [...prev];
          next[i] = true;
          return next;
        });
      }, i * staggerDelay);
      timeouts.push(timeout);
    }

    return () => {
      timeouts.forEach(clearTimeout);
    };
  }, [isVisible, count, staggerDelay]);

  return { containerRef, visibleItems, isVisible };
};

export default useScrollReveal;
