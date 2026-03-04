import { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { DEMO_PORTFOLIO } from '../App.jsx';
import { portfolioService, analysisService, stockService } from '../services/api.js';
import { 
  Network, 
  Activity, 
  TrendingUp, 
  AlertCircle,
  Info,
  Loader2,
  Target,
  Zap,
  Orbit,
  Move3d,
  RotateCw,
  Maximize2
} from 'lucide-react';

// Three.js imports
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { 
  OrbitControls, 
  Stars, 
  Html, 
  Trail,
  Float,
  Sphere,
  MeshDistortMaterial,
  Sparkles,
  Billboard,
  Text,
  Line,
  PerspectiveCamera
} from '@react-three/drei';
import { EffectComposer, Bloom, ChromaticAberration, Noise } from '@react-three/postprocessing';
import * as THREE from 'three';

// =============================================================================
// 3D CONSTELLATION - FORCE-DIRECTED GRAPH IN SPACE
// =============================================================================

function StockNode({ position, ticker, pnl, color, onHover, onClick, isHovered }) {
  const groupRef = useRef();
  const meshRef = useRef();
  const glowRef = useRef();
  const ringRef = useRef();
  const [hovered, setHovered] = useState(false);
  
  // Pulsing animation based on P&L magnitude
  const pulseSpeed = useMemo(() => {
    const absPnl = Math.abs(pnl || 0);
    return 0.5 + absPnl * 0.05;
  }, [pnl]);
  
  // Fixed node size - not based on value anymore for cleaner look
  const nodeSize = 0.7;
  
  useFrame((state) => {
    if (groupRef.current) {
      // Gentle floating motion for entire group
      const floatY = Math.sin(state.clock.elapsedTime * pulseSpeed + position[0]) * 0.2;
      groupRef.current.position.y = floatY;
    }
    
    if (meshRef.current) {
      // Rotation of the planet itself
      meshRef.current.rotation.y += 0.003;
      meshRef.current.rotation.x += 0.001;
      
      // Scale pulse on hover
      const targetScale = (isHovered || hovered) ? 1.4 : 1;
      meshRef.current.scale.lerp(new THREE.Vector3(targetScale, targetScale, targetScale), 0.1);
    }
    
    if (glowRef.current) {
      // Glow pulse
      const pulse = 1 + Math.sin(state.clock.elapsedTime * 2) * 0.2;
      glowRef.current.scale.setScalar(pulse * ((isHovered || hovered) ? 1.3 : 1));
    }
    
    if (ringRef.current) {
      // Ring rotation
      ringRef.current.rotation.z += 0.005;
    }
  });

  const handlePointerOver = (e) => {
    e.stopPropagation();
    setHovered(true);
    onHover(ticker);
    document.body.style.cursor = 'pointer';
  };

  const handlePointerOut = () => {
    setHovered(false);
    onHover(null);
    document.body.style.cursor = 'auto';
  };

  return (
    <group position={position}>
      {/* Floating group - everything moves together */}
      <group ref={groupRef}>
        {/* Outer Glow - scales with hover */}
        <mesh ref={glowRef}>
          <sphereGeometry args={[nodeSize * 1.8, 32, 32]} />
          <meshBasicMaterial 
            color={color} 
            transparent 
            opacity={isHovered || hovered ? 0.25 : 0.12} 
            side={THREE.BackSide}
          />
        </mesh>
        
        {/* Main Planet/Star */}
        <mesh 
          ref={meshRef}
          onPointerOver={handlePointerOver}
          onPointerOut={handlePointerOut}
          onClick={() => onClick(ticker)}
        >
          <sphereGeometry args={[nodeSize, 32, 32]} />
          <MeshDistortMaterial
            color={color}
            emissive={color}
            emissiveIntensity={isHovered || hovered ? 0.8 : 0.4}
            roughness={0.3}
            metalness={0.7}
            distort={0.12}
            speed={1.5}
          />
        </mesh>
        
        {/* Inner Core - brighter center */}
        <mesh>
          <sphereGeometry args={[nodeSize * 0.35, 16, 16]} />
          <meshBasicMaterial 
            color="#ffffff" 
            transparent 
            opacity={0.9}
          />
        </mesh>
        
        {/* Orbital Ring - tilted */}
        <mesh ref={ringRef} rotation={[Math.PI / 3, Math.PI / 6, 0]}>
          <torusGeometry args={[nodeSize * 1.6, 0.015, 8, 64]} />
          <meshBasicMaterial 
            color={color} 
            transparent 
            opacity={isHovered || hovered ? 0.5 : 0.25} 
          />
        </mesh>
        
        {/* Secondary ring - different angle */}
        <mesh rotation={[-Math.PI / 4, 0, Math.PI / 3]}>
          <torusGeometry args={[nodeSize * 1.4, 0.01, 8, 48]} />
          <meshBasicMaterial 
            color={color} 
            transparent 
            opacity={0.15} 
          />
        </mesh>
        
        {/* Label - attached to planet, closer */}
        <Billboard position={[0, nodeSize * 1.8, 0]}>
          <Text
            fontSize={0.4}
            color="white"
            anchorX="center"
            anchorY="middle"
            outlineWidth={0.03}
            outlineColor="#000000"
            letterSpacing={0.05}
          >
            {ticker}
          </Text>
          <Text
            position={[0, -0.35, 0]}
            fontSize={0.22}
            color={pnl >= 0 ? '#4ade80' : '#f87171'}
            anchorX="center"
            anchorY="middle"
            outlineWidth={0.02}
            outlineColor="#000000"
          >
            {pnl >= 0 ? '+' : ''}{pnl?.toFixed(1)}%
          </Text>
        </Billboard>
      </group>
    </group>
  );
}

function ConnectionLine({ start, end, correlation, opacity = 0.6 }) {
  const lineRef = useRef();
  const glowRef = useRef();
  const points = useMemo(() => [new THREE.Vector3(...start), new THREE.Vector3(...end)], [start, end]);
  
  // Color based on correlation
  const color = useMemo(() => {
    if (correlation > 0.7) return '#ef4444'; // High - Red
    if (correlation > 0.4) return '#f97316'; // Medium - Orange
    if (correlation > 0) return '#3b82f6';   // Low - Blue
    return '#10b981';                        // Negative - Green
  }, [correlation]);
  
  // Line width based on correlation strength
  const lineWidth = useMemo(() => {
    const absCorr = Math.abs(correlation);
    if (absCorr >= 0.7) return 4;      // Very thick for high correlation
    if (absCorr >= 0.4) return 2.5;    // Medium thickness
    return 1.5;                        // Thin for weak correlation
  }, [correlation]);
  
  // Glow intensity based on correlation
  const glowWidth = useMemo(() => {
    const absCorr = Math.abs(correlation);
    if (absCorr >= 0.7) return 12;     // Strong glow
    if (absCorr >= 0.4) return 6;      // Medium glow
    return 0;                          // No glow for weak correlations
  }, [correlation]);
  
  useFrame((state) => {
    if (lineRef.current) {
      // Animated pulse along the line for high correlations
      const absCorr = Math.abs(correlation);
      if (absCorr >= 0.7) {
        const pulse = 0.7 + Math.sin(state.clock.elapsedTime * 3) * 0.3;
        lineRef.current.material.opacity = opacity * pulse;
      } else {
        lineRef.current.material.opacity = opacity;
      }
    }
    if (glowRef.current) {
      const absCorr = Math.abs(correlation);
      if (absCorr >= 0.7) {
        const pulse = 0.5 + Math.sin(state.clock.elapsedTime * 2) * 0.2;
        glowRef.current.material.opacity = opacity * pulse * 0.4;
      }
    }
  });
  
  return (
    <group>
      {/* Glow effect for high correlations */}
      {glowWidth > 0 && (
        <Line
          ref={glowRef}
          points={points}
          color={color}
          lineWidth={glowWidth}
          transparent
          opacity={opacity * 0.3}
        />
      )}
      {/* Main line */}
      <Line
        ref={lineRef}
        points={points}
        color={color}
        lineWidth={lineWidth}
        transparent
        opacity={opacity}
      />
    </group>
  );
}

function ParticleField() {
  const count = 2000;
  const meshRef = useRef();
  
  const [positions, velocities] = useMemo(() => {
    const pos = new Float32Array(count * 3);
    const vel = [];
    
    for (let i = 0; i < count; i++) {
      const i3 = i * 3;
      pos[i3] = (Math.random() - 0.5) * 100;
      pos[i3 + 1] = (Math.random() - 0.5) * 100;
      pos[i3 + 2] = (Math.random() - 0.5) * 100;
      
      vel.push({
        x: (Math.random() - 0.5) * 0.02,
        y: (Math.random() - 0.5) * 0.02,
        z: (Math.random() - 0.5) * 0.02
      });
    }
    
    return [pos, vel];
  }, []);
  
  useFrame(() => {
    if (!meshRef.current) return;
    
    const pos = meshRef.current.geometry.attributes.position.array;
    
    for (let i = 0; i < count; i++) {
      const i3 = i * 3;
      pos[i3] += velocities[i].x;
      pos[i3 + 1] += velocities[i].y;
      pos[i3 + 2] += velocities[i].z;
      
      // Wrap around
      if (Math.abs(pos[i3]) > 50) velocities[i].x *= -1;
      if (Math.abs(pos[i3 + 1]) > 50) velocities[i].y *= -1;
      if (Math.abs(pos[i3 + 2]) > 50) velocities[i].z *= -1;
    }
    
    meshRef.current.geometry.attributes.position.needsUpdate = true;
  });
  
  return (
    <points ref={meshRef}>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          count={count}
          array={positions}
          itemSize={3}
        />
      </bufferGeometry>
      <pointsMaterial
        size={0.15}
        color="#6366f1"
        transparent
        opacity={0.6}
        sizeAttenuation
      />
    </points>
  );
}

function Constellation3D({ holdings, correlations, onNodeHover }) {
  const [hoveredTicker, setHoveredTicker] = useState(null);
  const [selectedTicker, setSelectedTicker] = useState(null);
  const [autoRotate, setAutoRotate] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const controlsRef = useRef();
  const containerRef = useRef(null);
  
  // Handle fullscreen toggle
  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    
    try {
      if (!document.fullscreenElement) {
        await containerRef.current.requestFullscreen();
        setIsFullscreen(true);
      } else {
        await document.exitFullscreen();
        setIsFullscreen(false);
      }
    } catch (err) {
      console.error('Fullscreen error:', err);
    }
  };
  
  // Listen for fullscreen changes (user pressing ESC)
  useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(!!document.fullscreenElement);
    };
    document.addEventListener('fullscreenchange', handleFullscreenChange);
    return () => document.removeEventListener('fullscreenchange', handleFullscreenChange);
  }, []);
  
  // Physics simulation for node positioning
  const nodes = useMemo(() => {
    if (!holdings?.length) return [];
    
    const positions = {};
    
    // Initialize with spherical distribution
    holdings.forEach((h, i) => {
      const theta = (i / holdings.length) * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const radius = 8 + Math.random() * 4;
      
      positions[h.ticker] = {
        ticker: h.ticker,
        name: h.name,
        value: h.current_value,
        pnl: h.pnl_percent,
        sector: h.sector,
        x: radius * Math.sin(phi) * Math.cos(theta),
        y: radius * Math.sin(phi) * Math.sin(theta),
        z: radius * Math.cos(phi),
        vx: 0, vy: 0, vz: 0
      };
    });
    
    // Force-directed simulation iterations
    const iterations = 150;
    for (let iter = 0; iter < iterations; iter++) {
      // Repulsion between all nodes (prevents overlap)
      holdings.forEach((h1, i) => {
        holdings.forEach((h2, j) => {
          if (i >= j) return;
          
          const n1 = positions[h1.ticker];
          const n2 = positions[h2.ticker];
          
          const dx = n2.x - n1.x;
          const dy = n2.y - n1.y;
          const dz = n2.z - n1.z;
          const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
          
          // Softer repulsion to allow clustering
          const force = 25 / (dist * dist);
          const fx = (dx / dist) * force;
          const fy = (dy / dist) * force;
          const fz = (dz / dist) * force;
          
          n1.vx -= fx; n1.vy -= fy; n1.vz -= fz;
          n2.vx += fx; n2.vy += fy; n2.vz += fz;
        });
      });
      
      // Attraction/Repulsion based on correlation
      correlations.forEach(c => {
        if (c.ticker1 === c.ticker2) return;
        if (Math.abs(c.correlation) < 0.1) return; // Skip very weak correlations
        
        const n1 = positions[c.ticker1];
        const n2 = positions[c.ticker2];
        if (!n1 || !n2) return;
        
        const dx = n2.x - n1.x;
        const dy = n2.y - n1.y;
        const dz = n2.z - n1.z;
        const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        
        // Use absolute correlation for strength, but sign determines direction
        const absCorr = Math.abs(c.correlation);
        // Stronger attraction for high correlations
        const strength = absCorr * (absCorr > 0.6 ? 0.25 : 0.12);
        
        // Target distance: 
        // - High positive correlation (0.8+) -> very close together (dist 1.5-2.5)
        // - Medium correlation (0.4-0.7) -> medium distance (dist 4-6)
        // - Low correlation (0.1-0.4) -> far apart (dist 8-10)
        // - Negative correlation -> pushed to opposite sides
        let targetDist;
        if (c.correlation > 0) {
          // Positive correlation: close together
          if (c.correlation >= 0.7) {
            // High correlation - very tight cluster
            targetDist = 2.5 - (c.correlation - 0.7) * 3; // 0.9 -> 1.4, 0.7 -> 2.5
          } else if (c.correlation >= 0.4) {
            // Medium correlation
            targetDist = 5 - (c.correlation - 0.4) * 8; // 0.4 -> 5, 0.7 -> 2.6
          } else {
            // Low correlation
            targetDist = 8 - c.correlation * 7.5; // 0.1 -> 7.25, 0.4 -> 5
          }
        } else {
          // Negative correlation: push apart more strongly
          targetDist = 10 + absCorr * 6; // -0.8 -> 14.8, -0.1 -> 10.6
        }
        
        const force = (dist - targetDist) * strength;
        
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        const fz = (dz / dist) * force;
        
        n1.vx += fx; n1.vy += fy; n1.vz += fz;
        n2.vx -= fx; n2.vy -= fy; n2.vz -= fz;
      });
      
      // Apply velocities with damping
      Object.values(positions).forEach(n => {
        n.vx *= 0.92;
        n.vy *= 0.92;
        n.vz *= 0.92;
        n.x += n.vx;
        n.y += n.vy;
        n.z += n.vz;
        
        // Center gravity - weaker to allow clusters to form away from center
        n.x *= 0.995;
        n.y *= 0.995;
        n.z *= 0.995;
      });
    }
    
    return Object.values(positions);
  }, [holdings, correlations]);
  
  // Get color based on P&L
  const getNodeColor = useCallback((pnl) => {
    if (pnl >= 10) return '#059669';
    if (pnl >= 0) return '#10b981';
    if (pnl >= -5) return '#f59e0b';
    return '#ef4444';
  }, []);
  
  // Filter connections for ALL correlations (including negative)
  const connections = useMemo(() => {
    if (!correlations?.length || !nodes.length) return [];
    
    return correlations.filter(c => {
      if (c.ticker1 === c.ticker2) return false;
      // Show all correlations, even weak ones
      return nodes.find(n => n.ticker === c.ticker1) && nodes.find(n => n.ticker === c.ticker2);
    });
  }, [correlations, nodes]);
  
  // Get correlations for a specific ticker (remove duplicates - only show A-B, not B-A)
  const getTickerCorrelations = (ticker) => {
    if (!ticker || !correlations?.length) return [];
    
    const seen = new Set();
    return correlations
      .filter(c => {
        if (c.ticker1 === c.ticker2) return false;
        if (c.ticker1 !== ticker && c.ticker2 !== ticker) return false;
        
        // Create unique key for pair (sorted alphabetically)
        const otherTicker = c.ticker1 === ticker ? c.ticker2 : c.ticker1;
        const pairKey = [ticker, otherTicker].sort().join('-');
        
        if (seen.has(pairKey)) return false;
        seen.add(pairKey);
        return true;
      })
      .sort((a, b) => Math.abs(b.correlation) - Math.abs(a.correlation));
  };
  
  const handleNodeHover = (ticker) => {
    setHoveredTicker(ticker);
    onNodeHover?.(ticker);
  };
  
  const hoveredNodeData = hoveredTicker ? nodes.find(n => n.ticker === hoveredTicker) : null;
  const hoveredCorrelations = getTickerCorrelations(hoveredTicker);
  
  return (
    <div 
      ref={containerRef}
      className={`relative w-full rounded-2xl overflow-hidden bg-gradient-to-b from-gray-950 via-gray-900 to-black border border-gray-800 ${
        isFullscreen ? 'h-screen fixed inset-0 z-50 rounded-none border-none' : 'h-[400px] sm:h-[500px] md:h-[600px]'
      }`}
    >
      {/* Fixed corner info panel */}
      {hoveredNodeData && (
        <div className="absolute top-14 sm:top-4 left-2 sm:left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-lg sm:rounded-xl p-1.5 sm:p-3 border border-gray-800 min-w-[130px] sm:min-w-[200px] max-w-[150px] sm:max-w-[260px]">
          <div>
            <div className="flex items-center gap-1.5 sm:gap-2 mb-1.5 sm:mb-2">
              <div 
                className="w-2 h-2 sm:w-3 sm:h-3 rounded-full"
                style={{ backgroundColor: getNodeColor(hoveredNodeData.pnl) }}
              />
              <span className="text-white font-bold text-xs sm:text-base">{hoveredNodeData.ticker}</span>
            </div>
            <p className="text-gray-400 text-[10px] sm:text-xs mb-1.5 sm:mb-2 truncate">{hoveredNodeData.name}</p>
            
            <div className="space-y-0.5 sm:space-y-1 text-[10px] sm:text-xs">
              <div className="flex justify-between">
                <span className="text-gray-500">Value:</span>
                <span className="text-white">${hoveredNodeData.value?.toLocaleString()}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-500">P&L:</span>
                <span className={hoveredNodeData.pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                  {hoveredNodeData.pnl >= 0 ? '+' : ''}{hoveredNodeData.pnl?.toFixed(1)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-500">Sector:</span>
                <span className="text-blue-400">{hoveredNodeData.sector}</span>
              </div>
            </div>
            
            {hoveredCorrelations.length > 0 && (
              <div className="mt-2 sm:mt-3 pt-2 sm:pt-3 border-t border-gray-800/50">
                <p className="text-gray-500 text-[10px] sm:text-xs mb-1">Top correlations:</p>
                <div className="space-y-0.5 max-h-[60px] sm:max-h-[80px] overflow-y-auto">
                  {hoveredCorrelations.slice(0, 3).map((corr, i) => {
                    const otherTicker = corr.ticker1 === hoveredTicker ? corr.ticker2 : corr.ticker1;
                    const absCorr = Math.abs(corr.correlation);
                    return (
                      <div key={i} className="flex justify-between items-center text-[10px] sm:text-xs">
                        <span className="text-gray-400">{otherTicker}</span>
                        <span 
                          className="font-mono"
                          style={{ 
                            color: corr.correlation > 0 ? '#ef4444' : '#10b981',
                            opacity: absCorr < 0.3 ? 0.5 : 1
                          }}
                        >
                          {(corr.correlation * 100).toFixed(0)}%
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      
      {/* Controls overlay */}
      <div className="absolute top-4 right-4 z-10 flex gap-2">
        <button
          onClick={() => setAutoRotate(!autoRotate)}
          className={`p-1.5 sm:p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            autoRotate 
              ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-emerald-500/50'
          }`}
          title={autoRotate ? 'Pause Rotation' : 'Start Rotation'}
        >
          {autoRotate ? (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="currentColor" viewBox="0 0 24 24">
              <rect x="6" y="4" width="4" height="16" rx="1" />
              <rect x="14" y="4" width="4" height="16" rx="1" />
            </svg>
          ) : (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          )}
        </button>
        <button
          onClick={toggleFullscreen}
          className={`p-1.5 sm:p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            isFullscreen 
              ? 'bg-purple-500/20 border-purple-500/50 text-purple-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-purple-500/50'
          }`}
          title={isFullscreen ? 'Exit Fullscreen' : 'Enter Fullscreen'}
        >
          {isFullscreen ? (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 9L4 4m0 0l5 5M4 4h5m11 11l-5 5m5-5v5m0-5h-5" />
            </svg>
          ) : (
            <Maximize2 className="w-5 h-5" />
          )}
        </button>
      </div>
      
      {/* Legend moved below graph */}
      <Canvas camera={{ position: [0, 0, 25], fov: 60 }}>
        <color attach="background" args={['#020617']} />
        
        {/* Lighting */}
        <ambientLight intensity={0.3} />
        <pointLight position={[10, 10, 10]} intensity={1} color="#6366f1" />
        <pointLight position={[-10, -10, -10]} intensity={0.5} color="#ec4899" />
        <pointLight position={[0, 20, 0]} intensity={0.5} color="#10b981" />
        
        {/* Stars background */}
        <Stars radius={100} depth={50} count={5000} factor={4} saturation={0} fade speed={1} />
        
        {/* Animated particles */}
        <ParticleField />
        
        {/* Connection lines - show all including negative */}
        {connections.map((conn, idx) => {
          const n1 = nodes.find(n => n.ticker === conn.ticker1);
          const n2 = nodes.find(n => n.ticker === conn.ticker2);
          if (!n1 || !n2) return null;
          
          // Show all correlations, highlight connected to hovered node
          const isConnectedToHover = hoveredTicker && 
            (conn.ticker1 === hoveredTicker || conn.ticker2 === hoveredTicker);
          
          // Opacity based on correlation strength and hover state
          let opacity;
          if (hoveredTicker) {
            opacity = isConnectedToHover ? 1.0 : 0.03;
          } else {
            // Stronger visibility differentiation:
            // High correlation (>0.7): very visible
            // Medium correlation (0.3-0.7): moderately visible
            // Low correlation (<0.3): subtle
            const absCorr = Math.abs(conn.correlation);
            if (absCorr >= 0.7) {
              opacity = 0.85;
            } else if (absCorr >= 0.4) {
              opacity = 0.5;
            } else {
              opacity = 0.15;
            }
          }
          
          return (
            <ConnectionLine
              key={idx}
              start={[n1.x, n1.y, n1.z]}
              end={[n2.x, n2.y, n2.z]}
              correlation={conn.correlation}
              opacity={opacity}
            />
          );
        })}
        
        {/* Stock nodes */}
        {nodes.map((node) => (
          <StockNode
            key={node.ticker}
            position={[node.x, node.y, node.z]}
            ticker={node.ticker}
            pnl={node.pnl}
            color={getNodeColor(node.pnl)}
            onHover={handleNodeHover}
            onClick={setSelectedTicker}
            isHovered={hoveredTicker === node.ticker}
          />
        ))}
        
        {/* Camera controls */}
        <OrbitControls 
          ref={controlsRef}
          enablePan={true}
          enableZoom={true}
          enableRotate={true}
          autoRotate={autoRotate}
          autoRotateSpeed={0.5}
          minDistance={10}
          maxDistance={60}
        />
        
        {/* Post-processing effects */}
        <EffectComposer>
          <Bloom intensity={1.5} luminanceThreshold={0.2} luminanceSmoothing={0.9} />
          <ChromaticAberration offset={[0.001, 0.001]} />
          <Noise opacity={0.03} />
        </EffectComposer>
      </Canvas>
    </div>
  );
}

// =============================================================================
// 3D CORRELATION MATRIX - ANIMATED CUBE/GRID
// =============================================================================

function CorrelationBar3D({ x, z, height, color, ticker1, ticker2, correlation, onHover }) {
  const meshRef = useRef();
  const [hovered, setHovered] = useState(false);
  
  // Determine if negative correlation
  const isNegative = correlation < 0;
  const absHeight = Math.max(height, 0.1);
  
  useFrame((state) => {
    if (meshRef.current) {
      // Gentle wave animation
      const wave = Math.sin(state.clock.elapsedTime * 2 + x * 0.5 + z * 0.5) * 0.05;
      
      // For negative: bar extends downward from 0
      // For positive: bar extends upward from 0
      if (isNegative) {
        meshRef.current.position.y = -absHeight / 2 + wave;
      } else {
        meshRef.current.position.y = absHeight / 2 + wave;
      }
      
      // Scale on hover
      const targetScale = hovered ? 1.15 : 1;
      meshRef.current.scale.setScalar(THREE.MathUtils.lerp(meshRef.current.scale.x, targetScale, 0.1));
    }
  });
  
  const handlePointerOver = () => {
    setHovered(true);
    onHover?.({ ticker1, ticker2, correlation, x, z });
  };
  
  const handlePointerOut = () => {
    setHovered(false);
    onHover?.(null);
  };
  
  return (
    <group position={[x, 0, z]}>
      {/* The bar - extends from 0 in the appropriate direction */}
      <mesh 
        ref={meshRef}
        onPointerOver={handlePointerOver}
        onPointerOut={handlePointerOut}
      >
        <boxGeometry args={[0.7, absHeight, 0.7]} />
        <meshStandardMaterial 
          color={color} 
          emissive={color}
          emissiveIntensity={hovered ? 0.6 : 0.25}
          roughness={0.3}
          metalness={0.7}
        />
      </mesh>
      
      {/* Value label - always above the bar */}
      {hovered && (
        <Billboard position={[0, isNegative ? -absHeight - 0.6 : absHeight + 0.6, 0]}>
          <Text
            fontSize={0.28}
            color="white"
            anchorX="center"
            anchorY="middle"
            outlineWidth={0.02}
            outlineColor="#000000"
          >
            {correlation.toFixed(2)}
          </Text>
        </Billboard>
      )}
    </group>
  );
}

function CorrelationMatrix3D({ correlations, tickers, t }) {
  const [hoveredCell, setHoveredCell] = useState(null);
  
  const getColor = (val) => {
    if (val >= 0.7) return '#ef4444';
    if (val >= 0.4) return '#f97316';
    if (val >= 0) return '#3b82f6';
    return '#10b981';
  };
  
  const getHeight = (val) => {
    // Map correlation -1 to 1, with 0 at minimum height
    // Negative correlations: bar goes downward from 0
    // Positive correlations: bar goes upward from 0
    const absVal = Math.abs(val);
    // Scale: minimum height 0.2, max height 2.0
    return 0.2 + absVal * 1.8;
  };
  
  const bars = useMemo(() => {
    const result = [];
    const spacing = 1.2;
    const offset = ((tickers.length - 1) * spacing) / 2;
    
    tickers.forEach((t1, i) => {
      tickers.forEach((t2, j) => {
        const cell = correlations.find(d => d.ticker1 === t1 && d.ticker2 === t2);
        const val = i === j ? 1 : (cell?.correlation ?? 0);
        
        result.push({
          key: `${t1}-${t2}`,
          x: i * spacing - offset,
          z: j * spacing - offset,
          height: getHeight(val),
          color: i === j ? '#4b5563' : getColor(val),
          ticker1: t1,
          ticker2: t2,
          correlation: val,
          isDiagonal: i === j
        });
      });
    });
    
    return result;
  }, [correlations, tickers]);
  
  return (
    <div className="relative w-full h-[350px] sm:h-[400px] md:h-[500px] rounded-2xl overflow-hidden bg-gradient-to-b from-gray-900 to-gray-950 border border-gray-800">
      {/* Fixed corner info panel */}
      {hoveredCell && (
        <div className="absolute top-14 sm:top-4 left-2 sm:left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-lg sm:rounded-xl p-2 sm:p-4 border border-gray-800 min-w-[140px] sm:min-w-[200px] max-w-[160px] sm:max-w-none">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-white font-bold text-sm sm:text-base">{hoveredCell.ticker1}</span>
              <span className="text-gray-500">↔</span>
              <span className="text-white font-bold text-sm sm:text-base">{hoveredCell.ticker2}</span>
            </div>
            <div className="flex items-center gap-2">
              <span 
                className="text-xl sm:text-2xl font-bold"
                style={{ color: hoveredCell.correlation >= 0 ? '#3b82f6' : '#10b981' }}
              >
                {(hoveredCell.correlation * 100).toFixed(0)}%
              </span>
              <span className="text-gray-500 text-xs sm:text-sm">
                {hoveredCell.correlation >= 0.7 ? 'High' : 
                 hoveredCell.correlation >= 0.4 ? 'Medium' : 
                 hoveredCell.correlation >= 0 ? 'Low' : 'Negative'}
              </span>
            </div>
          </div>
        </div>
      )}
      
      <Canvas camera={{ position: [12, 10, 12], fov: 50 }}>
        <color attach="background" args={['#0f172a']} />
        
        <ambientLight intensity={0.4} />
        <directionalLight position={[5, 10, 5]} intensity={1} />
        <pointLight position={[-5, 5, -5]} intensity={0.5} color="#6366f1" />
        
        {/* Grid */}
        <gridHelper args={[20, 20, '#1e293b', '#1e293b']} position={[0, 0, 0]} />
        
        {/* Axis labels */}
        {tickers.map((ticker, i) => {
          const spacing = 1.2;
          const offset = ((tickers.length - 1) * spacing) / 2;
          const pos = i * spacing - offset;
          
          return (
            <group key={ticker}>
              {/* X-axis label */}
              <Billboard position={[pos, 0.1, offset + 1]}>
                <Text fontSize={0.25} color="#94a3b8" anchorX="center">
                  {ticker}
                </Text>
              </Billboard>
              {/* Z-axis label */}
              <Billboard position={[offset + 1, 0.1, pos]}>
                <Text fontSize={0.25} color="#94a3b8" anchorX="center">
                  {ticker}
                </Text>
              </Billboard>
            </group>
          );
        })}
        
        {/* Correlation bars */}
        {bars.map(bar => (
          <CorrelationBar3D
            key={bar.key}
            x={bar.x}
            z={bar.z}
            height={bar.height}
            color={bar.color}
            ticker1={bar.ticker1}
            ticker2={bar.ticker2}
            correlation={bar.correlation}
            onHover={setHoveredCell}
          />
        ))}
        
        <OrbitControls 
          enablePan={true}
          enableZoom={true}
          enableRotate={true}
          autoRotate={false}
          minDistance={8}
          maxDistance={25}
          maxPolarAngle={Math.PI / 2.2}
        />
        
        <EffectComposer>
          <Bloom intensity={0.8} luminanceThreshold={0.3} />
        </EffectComposer>
      </Canvas>
    </div>
  );
}

// =============================================================================
// =============================================================================
// 3D PULSE VISUALIZATION - Energy Pillars representing stock vitality
// Each pillar pulses with intensity based on Flux Score
// =============================================================================
// X = Beta (systematic risk), Z = 1Y Return, Y = Flux Score
// =============================================================================

// Calculate 1-year return from price history
// Returns actual value, but capped at 100% for positioning
function calculateReturn(prices) {
  if (!prices || prices.length < 2) return 0;
  const startPrice = prices[0];
  const endPrice = prices[prices.length - 1];
  const return_ = (endPrice - startPrice) / startPrice;
  // Return actual value (can be > 100%), cap only for positioning
  return return_;
}

// Cap return for axis positioning at 100%
function capReturnForAxis(returnDecimal) {
  return Math.max(-1, Math.min(1, returnDecimal));
}

// Format return for display - shows "100%+" for values above 100%
function formatReturn(returnDecimal) {
  const percent = returnDecimal * 100;
  if (percent > 100) return '100%+';
  return `${percent.toFixed(1)}%`;
}

// Elegant glowing pillar/crystal design
function StockPillar({ x, z, fluxScore, beta, return_, ticker, sector, sectorGroup, isHovered, onHover }) {
  const groupRef = useRef();
  const height = fluxScore * 5;
  
  // Color based on flux score - elegant gradient
  const getColor = () => {
    if (fluxScore > 0.8) return '#fbbf24';      // Amber
    if (fluxScore > 0.65) return '#22d3ee';     // Cyan
    if (fluxScore > 0.5) return '#60a5fa';      // Blue
    if (fluxScore > 0.35) return '#a78bfa';     // Purple
    return '#f472b6'; // Pink
  };
  
  const color = getColor();
  
  useFrame((state) => {
    if (!groupRef.current) return;
    const time = state.clock.elapsedTime;
    // Gentle pulse
    const pulse = 1 + Math.sin(time * 1.5) * 0.03;
    groupRef.current.scale.y = pulse;
  });
  
  const handlePointerOver = (e) => {
    e.stopPropagation();
    onHover({ ticker, beta, return_, fluxScore, x, z, height, sector, sectorGroup });
    document.body.style.cursor = 'pointer';
  };
  
  const handlePointerOut = () => {
    onHover(null);
    document.body.style.cursor = 'auto';
  };
  
  return (
    <group position={[x, 0, z]}>
      {/* The pillar group */}
      <group ref={groupRef} position={[0, height / 2, 0]}>
        {/* Main crystal pillar */}
        <mesh onPointerOver={handlePointerOver} onPointerOut={handlePointerOut}>
          <cylinderGeometry args={[0.15, 0.25, height, 8]} />
          <meshStandardMaterial
            color={color}
            emissive={color}
            emissiveIntensity={isHovered ? 1.2 : 0.8}
            roughness={0.2}
            metalness={0.8}
            transparent
            opacity={0.9}
          />
        </mesh>
        
        {/* Inner bright core */}
        <mesh>
          <cylinderGeometry args={[0.08, 0.12, height * 0.95, 8]} />
          <meshBasicMaterial
            color="#ffffff"
            transparent
            opacity={0.6}
          />
        </mesh>
        
        {/* Top cap - glowing sphere */}
        <mesh position={[0, height / 2, 0]}>
          <sphereGeometry args={[0.3 + fluxScore * 0.1, 16, 16]} />
          <meshStandardMaterial
            color="#ffffff"
            emissive={color}
            emissiveIntensity={isHovered ? 3 : 2}
            roughness={0.1}
            metalness={0.9}
          />
        </mesh>
        
        {/* Outer glow layers */}
        {[0.4, 0.6, 0.9].map((radius, i) => (
          <mesh key={i} position={[0, height / 2, 0]}>
            <sphereGeometry args={[radius, 16, 16]} />
            <meshBasicMaterial
              color={color}
              transparent
              opacity={(isHovered ? 0.4 : 0.25) / (i + 1)}
              side={THREE.BackSide}
            />
          </mesh>
        ))}
      </group>
      
      {/* Label */}
      <Html position={[0, height + 1.2, 0]} center style={{ pointerEvents: 'none' }}>
        <div className="text-center">
          <div className="text-white text-sm font-bold whitespace-nowrap" style={{ textShadow: '0 0 8px rgba(0,0,0,0.9)' }}>
            {ticker}
          </div>
          <div className="text-yellow-400 text-xs font-semibold">
            {(fluxScore * 100).toFixed(0)}
          </div>
        </div>
      </Html>
      
      {/* Ground glow ring */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <ringGeometry args={[0.3, 0.6, 32]} />
        <meshBasicMaterial color={color} transparent opacity={0.3} />
      </mesh>
      
      {/* Hover tooltip */}
      {isHovered && (
        <Html position={[1, height + 0.5, 0]} style={{ pointerEvents: 'none' }}>
          <div className="bg-gray-900/95 backdrop-blur-xl border border-gray-700 rounded-xl p-3 shadow-2xl min-w-[180px]">
            <div className="text-white font-bold mb-1">{ticker}</div>
            {sectorGroup && (
              <div className="text-xs text-blue-400 mb-2">{sectorGroup}</div>
            )}
            <div className="space-y-1 text-xs">
              <div className="flex justify-between">
                <span className="text-gray-500">Beta (X):</span>
                <span className={beta != null ? 'text-orange-400' : 'text-gray-500'}>
                  {beta != null ? beta.toFixed(2) : 'No data'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-500">1Y Return (Z):</span>
                <span className={return_ >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                  {formatReturn(return_)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-500">Flux (Y):</span>
                <span className="text-purple-400">{(fluxScore * 100).toFixed(1)}</span>
              </div>
            </div>
          </div>
        </Html>
      )}
    </group>
  );
}

// 3D Axes with arrows - positioned in scene
function SceneAxes() {
  const arrowSize = 0.6;
  const axisLength = 18; // Extended to fit larger values
  
  return (
    <group>
      {/* X Axis - Beta (Orange) */}
      <Line points={[new THREE.Vector3(-axisLength, 0, 0), new THREE.Vector3(axisLength, 0, 0)]} color="#f97316" lineWidth={2} />
      <mesh position={[axisLength, 0, 0]} rotation={[0, 0, -Math.PI / 2]}>
        <coneGeometry args={[arrowSize, arrowSize * 2, 16]} />
        <meshBasicMaterial color="#f97316" />
      </mesh>
      <Billboard position={[axisLength + 1, 0.3, 0]}>
        <Text fontSize={0.5} color="#f97316" anchorX="center">Beta</Text>
      </Billboard>
      
      {/* Z Axis - 1Y Return (Emerald) */}
      <Line points={[new THREE.Vector3(0, 0, -axisLength), new THREE.Vector3(0, 0, axisLength)]} color="#10b981" lineWidth={2} />
      <mesh position={[0, 0, axisLength]} rotation={[Math.PI / 2, 0, 0]}>
        <coneGeometry args={[arrowSize, arrowSize * 2, 16]} />
        <meshBasicMaterial color="#10b981" />
      </mesh>
      <Billboard position={[0, 0.3, axisLength + 1]}>
        <Text fontSize={0.5} color="#10b981" anchorX="center">1Y Return</Text>
      </Billboard>
      
      {/* Y Axis - Flux Score (Purple) */}
      <Line points={[new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 6, 0)]} color="#8b5cf6" lineWidth={2} />
      <mesh position={[0, 6, 0]}>
        <coneGeometry args={[arrowSize, arrowSize * 2, 16]} />
        <meshBasicMaterial color="#8b5cf6" />
      </mesh>
      <Billboard position={[0, 7, 0]}>
        <Text fontSize={0.6} color="#8b5cf6" anchorX="center">Flux Score</Text>
      </Billboard>
    </group>
  );
}

function PulseGrid() {
  return (
    <group position={[0, 0, 0]}>
      {/* Main grid on XZ plane (Beta-1YReturn) */}
      <gridHelper args={[32, 32, '#374151', '#1f2937']} />
      
      {/* 3D Axes with arrows */}
      <SceneAxes />
    </group>
  );
}

function PulseView({ holdings, isDemoMode }) {
  const { t } = useTranslation();
  const [hoveredStock, setHoveredStock] = useState(null);
  const [autoRotate, setAutoRotate] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [stockData, setStockData] = useState({});
  const [loading, setLoading] = useState(true);
  const [isUpdating, setIsUpdating] = useState(false);
  const [fromCache, setFromCache] = useState(false);
  const [cacheTime, setCacheTime] = useState(null);
  const containerRef = useRef();
  
  // Load cached data from localStorage on mount
  useEffect(() => {
    if (!holdings?.length || isDemoMode) return;
    
    const cacheKey = `pulseData_${holdings.map(h => h.ticker).sort().join('_')}`;
    const cached = localStorage.getItem(cacheKey);
    
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        const age = Date.now() - (parsed.timestamp || 0);
        const oneDay = 24 * 60 * 60 * 1000;
        
        // Use cache if less than 1 day old
        if (age < oneDay && parsed.data && Object.keys(parsed.data).length > 0) {
          setStockData(parsed.data);
          setLoading(false);
          setFromCache(true);
          setCacheTime(parsed.timestamp);
        }
      } catch (e) {
        // Invalid cache, ignore
      }
    }
  }, [holdings, isDemoMode]);
  
  // Auto-save to localStorage when data changes
  useEffect(() => {
    if (!holdings?.length || isDemoMode || loading || Object.keys(stockData).length === 0) return;
    
    const cacheKey = `pulseData_${holdings.map(h => h.ticker).sort().join('_')}`;
    const toSave = {
      timestamp: Date.now(),
      data: stockData
    };
    localStorage.setItem(cacheKey, JSON.stringify(toSave));
  }, [stockData, holdings, isDemoMode, loading]);
  
  // Check for cached data on mount - only auto-fetch if no valid cache
  useEffect(() => {
    if (!holdings?.length) return;
    
    // Demo mode: generate random data immediately without loading
    if (isDemoMode) {
      const data = {};
      holdings.forEach((h) => {
        const randomFlux = 30 + Math.random() * 50;
        const randomBeta = 0.5 + Math.random() * 1.5;
        const randomReturn = -0.15 + Math.random() * 0.45;
        
        data[h.ticker] = {
          fluxScore: randomFlux / 100,
          beta: randomBeta,
          return_: randomReturn
        };
      });
      setStockData(data);
      setLoading(false);
      return;
    }
    
    const cacheKey = `pulseData_${holdings.map(h => h.ticker).sort().join('_')}`;
    const cached = localStorage.getItem(cacheKey);
    
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        const age = Date.now() - (parsed.timestamp || 0);
        const oneDay = 24 * 60 * 60 * 1000;
        
        // Use cache if less than 1 day old - don't auto-fetch
        if (age < oneDay && parsed.data && Object.keys(parsed.data).length > 0) {
          setStockData(parsed.data);
          setLoading(false);
          return; // Skip fetching - user can click "Update Data" to refresh
        }
      } catch (e) {
        // Invalid cache, continue to fetch
      }
    }
    
    // No valid cache - fetch data
    fetchData();
  }, [holdings, isDemoMode]);
  
  // Fetch data function - called when no cache or user clicks Update
  const fetchData = async () => {
    if (!holdings?.length) return;
    
    setLoading(true);
    setFromCache(false);
    setCacheTime(null);
    const data = {};
    
    // Demo mode: generate random data
    if (isDemoMode) {
      holdings.forEach((h) => {
        const randomFlux = 30 + Math.random() * 50;
        const randomBeta = 0.5 + Math.random() * 1.5;
        const randomReturn = -0.15 + Math.random() * 0.45;
        
        data[h.ticker] = {
          fluxScore: randomFlux / 100,
          beta: randomBeta,
          return_: randomReturn
        };
      });
      setStockData(data);
      setLoading(false);
      return;
    }
    
    // Real mode: fetch from API - sequential with delay to avoid rate limits
    const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));
    
    for (let i = 0; i < holdings.length; i++) {
      const h = holdings[i];
      try {
        if (i > 0) await delay(150);
        
        const fluxRes = await stockService.getFluxScore(h.ticker);
        const fluxScore = fluxRes.data?.flux_score ?? 50;
        
        let beta = null;
        try {
          const betaRes = await stockService.getBeta(h.ticker);
          beta = betaRes.data?.beta ?? null;
        } catch {
          try {
            const infoRes = await stockService.getInfo(h.ticker);
            beta = infoRes.data?.beta ?? null;
          } catch {
            beta = null;
          }
        }
        
        let return_ = 0;
        try {
          const historyRes = await stockService.getHistory(h.ticker, '1y');
          const prices = historyRes.data?.data?.map(d => d.close) || [];
          return_ = calculateReturn(prices);
        } catch {
          return_ = h.pnl_percent != null ? h.pnl_percent / 100 : 0;
        }
        
        data[h.ticker] = {
          fluxScore: fluxScore / 100,
          beta,
          return_
        };
      } catch (err) {
        console.error(`Error fetching data for ${h.ticker}:`, err);
        const fallbackFlux = h.pnl_percent != null ? Math.max(0, Math.min(100, 50 + h.pnl_percent)) : 50;
        data[h.ticker] = {
          fluxScore: fallbackFlux / 100,
          beta: null,
          return_: h.pnl_percent != null ? h.pnl_percent / 100 : 0
        };
      }
      
      if (i % 3 === 0) {
        setStockData({ ...data });
      }
    }
    
    setStockData(data);
    setLoading(false);
  };
  
  // Toggle fullscreen
  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    try {
      if (!document.fullscreenElement) {
        await containerRef.current.requestFullscreen();
        setIsFullscreen(true);
      } else {
        await document.exitFullscreen();
        setIsFullscreen(false);
      }
    } catch (err) {
      console.error('Fullscreen error:', err);
    }
  };
  
  useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(!!document.fullscreenElement);
    };
    document.addEventListener('fullscreenchange', handleFullscreenChange);
    return () => document.removeEventListener('fullscreenchange', handleFullscreenChange);
  }, []);
  
  // Major sector groups for clustering
  const getSectorGroup = (sector) => {
    if (!sector) return 'Other';
    const s = sector.toLowerCase();
    if (s.includes('technology') || s.includes('tech')) return 'Technology';
    if (s.includes('health') || s.includes('pharma') || s.includes('biotech')) return 'Healthcare';
    if (s.includes('financial') || s.includes('bank') || s.includes('insurance')) return 'Financials';
    if (s.includes('consumer') && s.includes('discret')) return 'Consumer Disc';
    if (s.includes('consumer') && s.includes('staple')) return 'Consumer Staples';
    if (s.includes('communication') || s.includes('telecom')) return 'Comm Services';
    if (s.includes('industrial')) return 'Industrials';
    if (s.includes('energy')) return 'Energy';
    if (s.includes('material')) return 'Materials';
    if (s.includes('utility') || s.includes('real estate')) return 'Utilities/REITs';
    return 'Other';
  };
  
  // Sector cluster offsets (subtle grouping)
  const sectorOffsets = {
    'Technology': { x: -1.5, z: -1.5 },
    'Healthcare': { x: 1.5, z: -1.5 },
    'Financials': { x: -1.5, z: 1.5 },
    'Consumer Disc': { x: 1.5, z: 1.5 },
    'Consumer Staples': { x: -0.8, z: -2.2 },
    'Comm Services': { x: 0.8, z: -2.2 },
    'Industrials': { x: -2.2, z: 0.8 },
    'Energy': { x: 2.2, z: 0.8 },
    'Materials': { x: -2.2, z: -0.8 },
    'Utilities/REITs': { x: 2.2, z: -0.8 },
    'Other': { x: 0, z: 0 }
  };
  
  // Position stocks: X=Beta, Z=1Y Return, Y=Flux
  const stocks = useMemo(() => {
    if (!holdings?.length) return [];
    
    return holdings.map((h) => {
      const data = stockData[h.ticker] || { beta: null, return_: 0, fluxScore: 0.5 };
      
      // X axis = Beta (systematic risk), typically 0.5 to 2.0
      let x;
      if (data.beta === null || data.beta === undefined) {
        x = (Math.random() - 0.5) * 2;
      } else {
        const normalizedBeta = Math.min(Math.max(data.beta, 0.3), 2.5);
        x = (normalizedBeta - 1.0) * 8;
      }
      
      // Z axis = 1Y Return, capped at 100% for positioning
      let z = capReturnForAxis(data.return_) * 10;
      
      // Add sector cluster offset (subtle grouping by major sector)
      const sectorGroup = getSectorGroup(h.sector);
      const offset = sectorOffsets[sectorGroup] || { x: 0, z: 0 };
      x += offset.x;
      z += offset.z;
      
      // Add small random jitter to prevent perfect overlap
      const jitter = 0.5;
      x += (Math.random() - 0.5) * jitter;
      z += (Math.random() - 0.5) * jitter;
      
      return {
        ticker: h.ticker,
        x,
        z,
        beta: data.beta,
        return_: data.return_,
        fluxScore: data.fluxScore,
        sector: h.sector,
        sectorGroup
      };
    });
  }, [holdings, stockData]);
  
  return (
    <div 
      ref={containerRef}
      className={`relative w-full rounded-2xl overflow-hidden bg-gradient-to-b from-gray-950 via-gray-900 to-black border border-gray-800 ${
        isFullscreen ? 'h-screen fixed inset-0 z-50 rounded-none border-none' : 'h-[400px] sm:h-[500px] md:h-[600px]'
      }`}
    >
      {/* Fixed corner info panel */}
      {(loading || hoveredStock) && (
        <div className="absolute top-14 sm:top-4 left-2 sm:left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-lg sm:rounded-xl p-1.5 sm:p-3 border border-gray-800 min-w-[130px] sm:min-w-[180px] max-w-[150px] sm:max-w-none">
          {loading ? (
            <div className="flex items-center gap-1.5 text-gray-400">
              <Loader2 className="w-3 h-3 animate-spin" />
              <span className="text-[10px] sm:text-sm">Loading...</span>
            </div>
          ) : (
            <div>
              <div className="flex items-center gap-1.5 sm:gap-2 mb-1 sm:mb-1.5">
                <div 
                  className="w-2 h-2 sm:w-3 sm:h-3 rounded-full"
                  style={{ 
                    backgroundColor: hoveredStock.fluxScore > 0.75 ? '#fef3c7' : 
                                    hoveredStock.fluxScore > 0.55 ? '#fcd34d' : 
                                    hoveredStock.fluxScore > 0.4 ? '#22d3ee' : 
                                    hoveredStock.fluxScore > 0.25 ? '#6366f1' : '#8b5cf6'
                  }}
                />
                <span className="text-white font-bold text-xs sm:text-base">{hoveredStock.ticker}</span>
              </div>
              {hoveredStock.sectorGroup && (
                <div className="text-[10px] sm:text-xs text-blue-400 mb-1.5 sm:mb-2">{hoveredStock.sectorGroup}</div>
              )}
              <div className="space-y-0.5 sm:space-y-1 text-[10px] sm:text-xs">
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">Beta:</span>
                  <span className={hoveredStock.beta != null ? 'text-orange-400 font-mono' : 'text-gray-500 font-mono'}>
                    {hoveredStock.beta != null ? hoveredStock.beta.toFixed(2) : 'N/A'}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">Return:</span>
                  <span className={hoveredStock.return_ >= 0 ? 'text-emerald-400 font-mono' : 'text-red-400 font-mono'}>
                    {formatReturn(hoveredStock.return_)}
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-gray-500">Flux:</span>
                  <span className="text-purple-400 font-mono">{(hoveredStock.fluxScore * 100).toFixed(0)}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
      
      {/* Demo indicator moved to title area */}
      {/* Update Data Button - shown after loading */}
      {!loading && !isDemoMode && (
        <div className="absolute top-6 sm:top-6 left-2 sm:left-4 z-10">
          <button
            onClick={async () => {
              setIsUpdating(true);
              setStockData({});
              setLoading(true);
              // Clear cache
              const cacheKey = `pulseData_${holdings.map(h => h.ticker).sort().join('_')}`;
              localStorage.removeItem(cacheKey);
              // Force refresh by reloading page after a short delay
              setTimeout(() => {
                window.location.reload();
              }, 500);
            }}
            disabled={isUpdating}
            className="p-1.5 sm:p-2 backdrop-blur rounded-lg border bg-blue-500/20 border-blue-500/50 text-blue-400 hover:bg-blue-500/30 transition-all duration-300 disabled:opacity-50 disabled:cursor-not-allowed"
            title="Fetch fresh data from APIs"
          >
            {isUpdating ? (
              <svg className="w-4 h-4 animate-spin" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
            ) : (
              <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
            )}
          </button>
        </div>
      )}
      
      {/* Controls */}
      <div className="absolute top-4 right-2 sm:right-4 z-20 flex gap-1 sm:gap-2">
        <button
          onClick={() => setAutoRotate(!autoRotate)}
          className={`p-1.5 sm:p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            autoRotate 
              ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-emerald-500/50'
          }`}
          title={autoRotate ? 'Pause Rotation' : 'Start Rotation'}
        >
          {autoRotate ? (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="currentColor" viewBox="0 0 24 24">
              <rect x="6" y="4" width="4" height="16" rx="1" />
              <rect x="14" y="4" width="4" height="16" rx="1" />
            </svg>
          ) : (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          )}
        </button>
        <button
          onClick={toggleFullscreen}
          className={`p-1.5 sm:p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            isFullscreen 
              ? 'bg-purple-500/20 border-purple-500/50 text-purple-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-purple-500/50'
          }`}
          title={isFullscreen ? 'Exit Fullscreen' : 'Enter Fullscreen'}
        >
          {isFullscreen ? (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 9L4 4m0 0l5 5M4 4h5m11 11l-5 5m5-5v5m0-5h-5" />
            </svg>
          ) : (
            <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
            </svg>
          )}
        </button>
      </div>
      
      <Canvas camera={{ position: [12, 10, 12], fov: 50 }}>
        <color attach="background" args={['#020617']} />
        
        <ambientLight intensity={0.4} />
        <pointLight position={[10, 15, 10]} intensity={1} color="#6366f1" />
        <pointLight position={[-10, 5, -10]} intensity={0.5} color="#ec4899" />
        
        {/* Pulse grid with axis labels */}
        <PulseGrid />
        
        {/* Elegant glowing pillars */}
        {stocks.map((stock) => (
          <StockPillar
            key={stock.ticker}
            x={stock.x}
            z={stock.z}
            fluxScore={stock.fluxScore}
            beta={stock.beta}
            return_={stock.return_}
            ticker={stock.ticker}
            sector={stock.sector}
            sectorGroup={stock.sectorGroup}
            isHovered={hoveredStock?.ticker === stock.ticker}
            onHover={setHoveredStock}
          />
        ))}
        
        <OrbitControls 
          enablePan={true}
          enableZoom={true}
          enableRotate={true}
          autoRotate={autoRotate}
          autoRotateSpeed={0.3}
          minDistance={8}
          maxDistance={100}
        />
        
        <EffectComposer>
          <Bloom intensity={1.5} luminanceThreshold={0.2} luminanceSmoothing={0.9} />
          <ChromaticAberration offset={[0.001, 0.001]} />
        </EffectComposer>
      </Canvas>
    </div>
  );
}

// =============================================================================
// INSIGHTS COMPONENT
// =============================================================================

function CorrelationInsights({ holdings, correlations, t }) {
  const insights = useMemo(() => {
    if (!correlations?.length || !holdings?.length) return [];
    
    const result = [];
    
    // Find highest correlations
    const highCorr = correlations
      .filter(c => c.correlation > 0.7 && c.ticker1 !== c.ticker2)
      .sort((a, b) => b.correlation - a.correlation)
      .slice(0, 3);
    
    if (highCorr.length > 0) {
      result.push({
        type: 'warning',
        icon: AlertCircle,
        title: t('fluxfield.highCorrelationTitle'),
        description: highCorr.map(c => 
          `${c.ticker1}-${c.ticker2} (${(c.correlation * 100).toFixed(0)}%)`
        ).join(', '),
        detail: t('fluxfield.highCorrelationDetail')
      });
    }
    
    // Find diversification opportunities
    const lowCorr = correlations
      .filter(c => c.correlation < 0.3 && c.correlation > -0.5 && c.ticker1 !== c.ticker2)
      .sort((a, b) => a.correlation - b.correlation)
      .slice(0, 3);
    
    if (lowCorr.length > 0) {
      result.push({
        type: 'success',
        icon: Target,
        title: t('fluxfield.diversifiedTitle'),
        description: lowCorr.map(c => 
          `${c.ticker1}-${c.ticker2} (${(c.correlation * 100).toFixed(0)}%)`
        ).join(', '),
        detail: t('fluxfield.diversifiedDetail')
      });
    }
    
    // Portfolio concentration warning
    const totalValue = holdings.reduce((sum, h) => sum + h.current_value, 0);
    const maxHolding = holdings.reduce((max, h) => h.current_value > max.current_value ? h : max, holdings[0]);
    const concentration = (maxHolding.current_value / totalValue) * 100;
    
    if (concentration > 40) {
      result.push({
        type: 'info',
        icon: Info,
        title: t('fluxfield.concentrationTitle'),
        description: `${maxHolding.ticker} (${concentration.toFixed(1)}%)`,
        detail: t('fluxfield.concentrationDetail')
      });
    }
    
    return result;
  }, [correlations, holdings, t]);

  if (!insights.length) return null;

  const typeStyles = {
    warning: 'border-amber-500/30 bg-amber-500/10',
    success: 'border-emerald-500/30 bg-emerald-500/10',
    info: 'border-blue-500/30 bg-blue-500/10'
  };

  const iconStyles = {
    warning: 'text-amber-400',
    success: 'text-emerald-400',
    info: 'text-blue-400'
  };

  return (
    <div className="space-y-3">
      {insights.map((insight, i) => {
        const Icon = insight.icon;
        return (
          <div 
            key={i} 
            className={`p-4 rounded-xl border ${typeStyles[insight.type]} flex gap-3 transition-all duration-300 hover:scale-[1.02]`}
          >
            <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${iconStyles[insight.type]}`} />
            <div>
              <h4 className="text-white font-medium text-sm">{insight.title}</h4>
              <p className="text-gray-300 text-sm mt-0.5">{insight.description}</p>
              <p className="text-gray-500 text-xs mt-1">{insight.detail}</p>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// =============================================================================
// MAIN COMPONENT
// =============================================================================

export default function FluxField() {
  const { t } = useTranslation();
  const { user, loading: authLoading } = useAuth();
  const [portfolios, setPortfolios] = useState([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState(null);
  const [holdings, setHoldings] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeView, setActiveView] = useState('constellation'); // 'constellation' | 'matrix' | 'pulse'
  const [hoveredNode, setHoveredNode] = useState(null);
  const isDemoMode = !authLoading && !user;

  useEffect(() => {
    // Wait for auth to finish loading before deciding what to do
    if (authLoading) return;
    
    if (isDemoMode) {
      // Use demo portfolio
      setPortfolios([DEMO_PORTFOLIO]);
      setSelectedPortfolio(DEMO_PORTFOLIO);
      setHoldings(DEMO_PORTFOLIO.holdings);
      
      // Generate demo correlations
      const demoCorrelations = generateDemoCorrelations(DEMO_PORTFOLIO.holdings);
      setCorrelations(demoCorrelations);
      setLoading(false);
      return;
    }
    
    fetchPortfolios();
  }, [user, authLoading]);

  const fetchPortfolios = async () => {
    try {
      const res = await portfolioService.getAll();
      setPortfolios(res.data);
      if (res.data.length > 0) {
        setSelectedPortfolio(res.data[0]);
        fetchHoldingsAndCorrelations(res.data[0].id);
      } else {
        setLoading(false);
      }
    } catch (err) {
      setError(t('fluxfield.errorLoad'));
      setLoading(false);
    }
  };

  const fetchHoldingsAndCorrelations = async (portfolioId) => {
    setLoading(true);
    try {
      const [holdingsRes, statsRes] = await Promise.all([
        portfolioService.getHoldings(portfolioId),
        analysisService.getStatistics(portfolioId)
      ]);
      
      setHoldings(holdingsRes.data.holdings || []);
      setCorrelations(statsRes.data.correlation_matrix || []);
    } catch (err) {
      setError(t('fluxfield.errorData'));
    } finally {
      setLoading(false);
    }
  };

  const handlePortfolioChange = (portfolioId) => {
    const portfolio = portfolios.find(p => p.id === Number(portfolioId));
    setSelectedPortfolio(portfolio);
    fetchHoldingsAndCorrelations(Number(portfolioId));
  };

  const tickers = holdings.map(h => h.ticker);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        <div className="h-20" />
        <div className="flex items-center justify-center h-[60vh]">
          <div className="flex flex-col items-center gap-4">
            <div className="relative">
              <div className="w-16 h-16 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
              <div className="absolute inset-0 w-16 h-16 border-4 border-purple-500/20 border-b-purple-500 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
            </div>
            <p className="text-gray-400 animate-pulse">{t('fluxfield.loading')}</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="h-20" />
      
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {/* Header */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 mb-8">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <div className="w-12 h-12 bg-gradient-to-br from-purple-500 via-blue-500 to-emerald-500 rounded-xl flex items-center justify-center shadow-lg shadow-purple-500/20 animate-pulse">
                <Orbit className="w-6 h-6 text-white" />
              </div>
              <div>
                <h1 className="text-3xl sm:text-4xl font-bold text-white bg-gradient-to-r from-white via-purple-200 to-emerald-200 bg-clip-text text-transparent">
                  {t('fluxfield.title')}
                </h1>
                <p className="text-gray-500 text-sm">{t('fluxfield.subtitle')}</p>
              </div>
            </div>
          </div>
          
          <div className="flex flex-wrap items-center gap-3">
            {/* View Toggle */}
            <div className="flex bg-gray-800/50 rounded-xl p-1 border border-gray-700">
              <button
                onClick={() => setActiveView('constellation')}
                className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-300 ${
                  activeView === 'constellation' 
                    ? 'bg-gradient-to-r from-purple-500 to-blue-500 text-white shadow-lg' 
                    : 'text-gray-400 hover:text-white'
                }`}
              >
                <Network className="w-4 h-4" />
                Space
              </button>
              <button
                onClick={() => setActiveView('matrix')}
                className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-300 ${
                  activeView === 'matrix' 
                    ? 'bg-gradient-to-r from-purple-500 to-blue-500 text-white shadow-lg' 
                    : 'text-gray-400 hover:text-white'
                }`}
              >
                <Move3d className="w-4 h-4" />
                Matrix
              </button>
              <button
                onClick={() => setActiveView('pulse')}
                className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-300 ${
                  activeView === 'pulse' 
                    ? 'bg-gradient-to-r from-purple-500 to-blue-500 text-white shadow-lg' 
                    : 'text-gray-400 hover:text-white'
                }`}
              >
                <Activity className="w-4 h-4" />
                Pulse
              </button>
            </div>
            
            {/* Portfolio Selector */}
            {!isDemoMode && portfolios.length > 0 && (
              <select 
                value={selectedPortfolio?.id || ''}
                onChange={(e) => handlePortfolioChange(e.target.value)}
                className="bg-gray-800 border border-gray-700 rounded-xl px-4 py-2.5 text-white text-sm focus:outline-none focus:border-purple-500 transition-colors"
              >
                {portfolios.map(p => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            )}
          </div>
        </div>

        {error && (
          <div className="mb-6 bg-red-500/10 border border-red-500/30 text-red-400 px-4 py-3 rounded-xl">
            {error}
          </div>
        )}

        {holdings.length < 2 ? (
          <div className="bg-gray-900/50 rounded-2xl p-12 border border-gray-800 text-center">
            <Activity className="w-12 h-12 text-gray-600 mx-auto mb-4" />
            <p className="text-gray-400">{t('fluxfield.minStocks')}</p>
          </div>
        ) : (
          <div className="space-y-6">
            {/* Main 3D Visualization */}
            <div className="bg-gray-900/30 backdrop-blur-sm rounded-3xl p-1 border border-gray-800/50">
              <div className="bg-gradient-to-br from-gray-900/50 to-black/50 rounded-[20px] p-4">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    {activeView === 'constellation' ? (
                      <>
                        <Zap className="w-5 h-5 text-purple-400" />
                        <h2 className="text-lg font-semibold text-white">{t('fluxfield.constellation')}</h2>
                      </>
                    ) : activeView === 'matrix' ? (
                      <>
                        <Activity className="w-5 h-5 text-blue-400" />
                        <h2 className="text-lg font-semibold text-white">{t('fluxfield.correlationMatrix')}</h2>
                      </>
                    ) : (
                      <>
                        <Activity className="w-5 h-5 text-emerald-400" />
                        <h2 className="text-lg font-semibold text-white">Pulse Energy</h2>
                        {isDemoMode && (
                          <span className="ml-2 px-2 py-0.5 bg-amber-500/20 border border-amber-500/30 rounded text-amber-400 text-xs">
                            Demo
                          </span>
                        )}
                      </>
                    )}
                  </div>
                  <div className="text-xs text-gray-500">
                    {activeView === 'constellation' ? 'Drag to rotate • Scroll to zoom • Hover nodes' : 
                     activeView === 'matrix' ? 'Drag to rotate • Hover bars for values' : 
                     'Drag to rotate • Hover pillars for metrics'}
                  </div>
                </div>
                
                {activeView === 'constellation' ? (
                  <div className="space-y-2">
                    <Constellation3D 
                      holdings={holdings} 
                      correlations={correlations}
                      onNodeHover={setHoveredNode}
                    />
                    {/* Legend below graph */}
                    <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[10px] sm:text-xs text-gray-500">
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-red-500 rounded" />
                        <span>High (&gt;70%)</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-orange-500 rounded" />
                        <span>Med</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-blue-500 rounded" />
                        <span>Low</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-emerald-500 rounded" />
                        <span>Neg</span>
                      </div>
                    </div>
                  </div>
                ) : activeView === 'matrix' ? (
                  <CorrelationMatrix3D 
                    correlations={correlations}
                    tickers={tickers}
                    t={t}
                  />
                ) : (
                  <div className="space-y-2">
                    <PulseView holdings={holdings} isDemoMode={isDemoMode} />
                    {/* Legend below graph */}
                    <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[10px] sm:text-xs text-gray-500">
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-orange-500 rounded" />
                        <span>X = Beta</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-emerald-500 rounded" />
                        <span>Z = 1Y Return</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-0.5 bg-purple-500 rounded" />
                        <span>Y = Flux Score</span>
                      </div>
                    </div>
                    {!isDemoMode && (
                      <div className="text-center text-[10px] sm:text-xs text-gray-600">
                        Press refresh button (↻) to update data
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Stats & Insights Grid */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Insights */}
              <div className="bg-gray-900/30 backdrop-blur-sm rounded-2xl p-6 border border-gray-800/50">
                <div className="flex items-center gap-2 mb-4">
                  <TrendingUp className="w-5 h-5 text-emerald-400" />
                  <h2 className="text-lg font-semibold text-white">{t('fluxfield.insights')}</h2>
                </div>
                <CorrelationInsights 
                  holdings={holdings} 
                  correlations={correlations} 
                  t={t} 
                />
              </div>

              {/* Quick Stats */}
              <div className="bg-gray-900/30 backdrop-blur-sm rounded-2xl p-6 border border-gray-800/50">
                <h3 className="text-sm font-medium text-gray-400 mb-4">{t('fluxfield.stats')}</h3>
                <div className="space-y-4">
                  <div className="flex items-center justify-between p-3 bg-gray-800/50 rounded-xl">
                    <span className="text-gray-400 flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-purple-500" />
                      {t('fluxfield.stocks')}
                    </span>
                    <span className="text-white font-bold text-xl">{holdings.length}</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-gray-800/50 rounded-xl">
                    <span className="text-gray-400 flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-blue-500" />
                      {t('fluxfield.connections')}
                    </span>
                    <span className="text-white font-bold text-xl">
                      {correlations.filter(c => Math.abs(c.correlation) > 0.3 && c.ticker1 !== c.ticker2).length}
                    </span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-gray-800/50 rounded-xl">
                    <span className="text-gray-400 flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-emerald-500" />
                      {t('fluxfield.avgCorr')}
                    </span>
                    <span className="text-white font-bold text-xl">
                      {(correlations.filter(c => c.ticker1 !== c.ticker2).reduce((sum, c) => sum + c.correlation, 0) / 
                        Math.max(1, correlations.filter(c => c.ticker1 !== c.ticker2).length) * 100).toFixed(1)}%
                    </span>
                  </div>
                </div>
              </div>

              {/* Hovered Node Info */}
              <div className="bg-gray-900/30 backdrop-blur-sm rounded-2xl p-6 border border-gray-800/50">
                <h3 className="text-sm font-medium text-gray-400 mb-4">Selected Node</h3>
                {hoveredNode ? (
                  (() => {
                    const node = holdings.find(h => h.ticker === hoveredNode);
                    if (!node) return null;
                    return (
                      <div className="space-y-3">
                        <div className="flex items-center gap-3">
                          <div className="w-12 h-12 rounded-full bg-gradient-to-br from-purple-500 to-blue-500 flex items-center justify-center">
                            <span className="text-white font-bold">{node.ticker[0]}</span>
                          </div>
                          <div>
                            <h4 className="text-white font-bold">{node.ticker}</h4>
                            <p className="text-gray-400 text-sm">{node.name}</p>
                          </div>
                        </div>
                        <div className="grid grid-cols-2 gap-3 pt-3 border-t border-gray-800">
                          <div>
                            <span className="text-gray-500 text-xs">Value</span>
                            <p className="text-white font-medium">${node.current_value?.toLocaleString()}</p>
                          </div>
                          <div>
                            <span className="text-gray-500 text-xs">P&L</span>
                            <p className={node.pnl_percent >= 0 ? 'text-emerald-400 font-medium' : 'text-red-400 font-medium'}>
                              {node.pnl_percent >= 0 ? '+' : ''}{node.pnl_percent?.toFixed(2)}%
                            </p>
                          </div>
                          <div className="col-span-2">
                            <span className="text-gray-500 text-xs">Sector</span>
                            <p className="text-blue-400 font-medium">{node.sector}</p>
                          </div>
                        </div>
                      </div>
                    );
                  })()
                ) : (
                  <div className="flex flex-col items-center justify-center h-32 text-gray-600">
                    <Orbit className="w-8 h-8 mb-2" />
                    <p className="text-sm">Hover over a node to see details</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// =============================================================================
// HELPER: Generate demo correlations
// =============================================================================

function generateDemoCorrelations(holdings) {
  const correlations = [];
  const tickers = holdings.map(h => h.ticker);
  
  // Predefined correlations for demo stocks
  const correlationMap = {
    'MSFT-NVDA': 0.75,
    'NVDA-MSFT': 0.75,
    'JPM-V': 0.68,
    'V-JPM': 0.68,
    'KO-WMT': 0.45,
    'WMT-KO': 0.45,
    'MSFT-JPM': 0.35,
    'JPM-MSFT': 0.35,
    'NVDA-V': 0.32,
    'V-NVDA': 0.32,
  };
  
  for (let i = 0; i < tickers.length; i++) {
    for (let j = 0; j < tickers.length; j++) {
      const key = `${tickers[i]}-${tickers[j]}`;
      let correlation;
      
      if (i === j) {
        correlation = 1.0;
      } else if (correlationMap[key]) {
        correlation = correlationMap[key];
      } else {
        // Random low correlation for other pairs
        correlation = 0.15 + Math.random() * 0.25;
      }
      
      correlations.push({
        ticker1: tickers[i],
        ticker2: tickers[j],
        correlation: correlation
      });
    }
  }
  
  return correlations;
}
