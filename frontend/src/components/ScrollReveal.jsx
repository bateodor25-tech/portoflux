import React from 'react';
import { useScrollReveal, useStaggerReveal } from '../hooks/useScrollReveal';

/**
 * Wrapper component for scroll reveal animation
 */
export const ScrollReveal = ({
  children,
  className = '',
  animation = 'slide-up',
  delay = 0,
  threshold = 0.1,
  as: Component = 'div',
  ...props
}) => {
  const { ref, isVisible } = useScrollReveal({ threshold });

  const getAnimationClasses = () => {
    const base = 'transition-all duration-500';
    const visible = isVisible ? 'visible' : '';
    
    switch (animation) {
      case 'slide-up':
        return `${base} slide-up ${visible}`;
      case 'slide-left':
        return `${base} slide-left ${visible}`;
      case 'slide-right':
        return `${base} slide-right ${visible}`;
      case 'scale':
        return `${base} scale-in ${visible}`;
      case 'fade':
        return `${base} fade-in ${isVisible ? 'opacity-100' : 'opacity-0'}`;
      default:
        return `${base} slide-up ${visible}`;
    }
  };

  const delayStyle = delay ? { transitionDelay: `${delay}ms` } : {};

  return (
    <Component
      ref={ref}
      className={`${getAnimationClasses()} ${className}`}
      style={delayStyle}
      {...props}
    >
      {children}
    </Component>
  );
};

/**
 * Container for staggered children animations
 */
export const StaggerContainer = ({
  children,
  className = '',
  staggerDelay = 100,
  childClassName = '',
  threshold = 0.1,
  ...props
}) => {
  const count = React.Children.count(children);
  const { containerRef, visibleItems } = useStaggerReveal(count, {
    staggerDelay,
    threshold,
  });

  return (
    <div ref={containerRef} className={className} {...props}>
      {React.Children.map(children, (child, index) => (
        <div
          className={`
            transition-all duration-500
            ${visibleItems[index] ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-8'}
            ${childClassName}
          `}
          style={{ transitionDelay: `${index * staggerDelay}ms` }}
        >
          {child}
        </div>
      ))}
    </div>
  );
};

/**
 * Section wrapper with reveal animation
 */
export const AnimatedSection = ({
  children,
  className = '',
  title,
  subtitle,
  id,
  ...props
}) => {
  const { ref: titleRef, isVisible: titleVisible } = useScrollReveal({ threshold: 0.2 });
  const { ref: contentRef, isVisible: contentVisible } = useScrollReveal({ threshold: 0.1 });

  return (
    <section id={id} className={`py-16 md:py-24 ${className}`} {...props}>
      {/* Section Header */}
      {(title || subtitle) && (
        <div
          ref={titleRef}
          className={`
            text-center mb-12 md:mb-16
            transition-all duration-700
            ${titleVisible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-8'}
          `}
        >
          {subtitle && (
            <p className="text-emerald-400 text-sm font-medium tracking-wider uppercase mb-3">
              {subtitle}
            </p>
          )}
          {title && (
            <h2 className="text-3xl md:text-4xl font-bold text-white">
              {title}
            </h2>
          )}
        </div>
      )}

      {/* Section Content */}
      <div
        ref={contentRef}
        className={`
          transition-all duration-700 delay-200
          ${contentVisible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-8'}
        `}
      >
        {children}
      </div>
    </section>
  );
};

export default ScrollReveal;
