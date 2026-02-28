import { useRef, useState, useCallback } from 'react';

/**
 * Hook for 3D tilt effect on cards
 * @param {Object} options - Configuration options
 * @returns {Object} Ref and style/state handlers
 */
export const use3DTilt = (options = {}) => {
  const {
    maxTilt = 10,
    perspective = 1000,
    scale = 1.02,
    speed = 400,
    glare = true,
  } = options;

  const ref = useRef(null);
  const [style, setStyle] = useState({});
  const [isHovered, setIsHovered] = useState(false);

  const handleMouseMove = useCallback((e) => {
    if (!ref.current) return;

    const element = ref.current;
    const rect = element.getBoundingClientRect();
    
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    
    const centerX = rect.width / 2;
    const centerY = rect.height / 2;
    
    const rotateX = ((y - centerY) / centerY) * -maxTilt;
    const rotateY = ((x - centerX) / centerX) * maxTilt;

    const glareX = (x / rect.width) * 100;
    const glareY = (y / rect.height) * 100;

    setStyle({
      transform: `
        perspective(${perspective}px)
        rotateX(${rotateX}deg)
        rotateY(${rotateY}deg)
        scale3d(${scale}, ${scale}, ${scale})
      `,
      transition: `transform ${speed}ms cubic-bezier(0.16, 1, 0.3, 1)`,
      '--glare-x': `${glareX}%`,
      '--glare-y': `${glareY}%`,
    });
  }, [maxTilt, perspective, scale, speed]);

  const handleMouseEnter = useCallback(() => {
    setIsHovered(true);
  }, []);

  const handleMouseLeave = useCallback(() => {
    setIsHovered(false);
    setStyle({
      transform: `
        perspective(${perspective}px)
        rotateX(0deg)
        rotateY(0deg)
        scale3d(1, 1, 1)
      `,
      transition: `transform ${speed}ms cubic-bezier(0.16, 1, 0.3, 1)`,
    });
  }, [perspective, speed]);

  const handlers = {
    onMouseMove: handleMouseMove,
    onMouseEnter: handleMouseEnter,
    onMouseLeave: handleMouseLeave,
  };

  return { ref, style, handlers, isHovered, glare };
};

export default use3DTilt;
