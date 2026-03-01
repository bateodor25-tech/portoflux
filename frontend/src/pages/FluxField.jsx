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
  const points = useMemo(() => [new THREE.Vector3(...start), new THREE.Vector3(...end)], [start, end]);
  
  // Color based on correlation
  const color = useMemo(() => {
    if (correlation > 0.7) return '#ef4444'; // High - red
    if (correlation > 0.4) return '#f97316'; // Medium - orange
    if (correlation >= 0) return '#3b82f6'; // Low - blue
    return '#10b981'; // Negative - emerald
  }, [correlation]);

  return (
    <Line
      ref={lineRef}
      points={points}
      color={color}
      lineWidth={1 + Math.abs(correlation) * 2}
      transparent
      opacity={opacity * Math.abs(correlation)}
    />
  );
}

function ParticleField() {
  const points = useMemo(() => {
    const p = [];
    for (let i = 0; i < 100; i++) {
      p.push([
        (Math.random() - 0.5) * 40,
        (Math.random() - 0.5) * 40,
        (Math.random() - 0.5) * 40
      ]);
    }
    return p;
  }, []);

  return (
    <Sparkles
      count={100}
      scale={40}
      size={2}
      speed={0.3}
      color="#ffffff"
      opacity={0.4}
    />
  );
}

function ConstellationView({ holdings, correlations, onSelectStock }) {
  const [hoveredTicker, setHoveredTicker] = useState(null);
  const [autoRotate, setAutoRotate] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const controlsRef = useRef();
  const containerRef = useRef();

  // Calculate 3D positions using force-directed layout
  const nodes = useMemo(() => {
    if (!holdings?.length) return [];
    
    const positions = {};
    const tickerList = holdings.map(h => h.ticker);
    
    // Initialize with random positions on a sphere
    tickerList.forEach((ticker, i) => {
      const phi = Math.acos(-1 + (2 * i) / tickerList.length);
      const theta = Math.sqrt(tickerList.length * Math.PI) * phi;
      const r = 8;
      
      positions[ticker] = {
        x: r * Math.cos(theta) * Math.sin(phi),
        y: r * Math.sin(theta) * Math.sin(phi),
        z: r * Math.cos(phi),
        ticker,
        pnl: holdings.find(h => h.ticker === ticker)?.pnl_percent || 0
      };
    });
    
    // Simple force-directed iteration
    for (let iter = 0; iter < 50; iter++) {
      // Repulsion
      tickerList.forEach(t1 => {
        tickerList.forEach(t2 => {
          if (t1 === t2) return;
          const dx = positions[t1].x - positions[t2].x;
          const dy = positions[t1].y - positions[t2].y;
          const dz = positions[t1].z - positions[t2].z;
          const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) + 0.1;
          const force = 2 / (dist * dist);
          
          positions[t1].x += (dx / dist) * force;
          positions[t1].y += (dy / dist) * force;
          positions[t1].z += (dz / dist) * force;
        });
      });
      
      // Attraction based on correlation
      correlations?.forEach(conn => {
        const n1 = positions[conn.ticker1];
        const n2 = positions[conn.ticker2];
        if (!n1 || !n2) return;
        
        const dx = n2.x - n1.x;
        const dy = n2.y - n1.y;
        const dz = n2.z - n1.z;
        const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) + 0.1;
        const force = conn.correlation * 0.05;
        
        n1.x += (dx / dist) * force;
        n1.y += (dy / dist) * force;
        n1.z += (dz / dist) * force;
        n2.x -= (dx / dist) * force;
        n2.y -= (dy / dist) * force;
        n2.z -= (dz / dist) * force;
      });
      
      // Center gravity
      tickerList.forEach(t => {
        positions[t].x *= 0.95;
        positions[t].y *= 0.95;
        positions[t].z *= 0.95;
      });
    }
    
    return Object.values(positions);
  }, [holdings, correlations]);

  const connections = useMemo(() => {
    if (!correlations?.length) return [];
    // Filter out duplicates (A-B vs B-A)
    const seen = new Set();
    return correlations.filter(c => {
      const key = [c.ticker1, c.ticker2].sort().join('-');
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [correlations]);

  const getNodeColor = (pnl) => {
    if (pnl > 10) return '#22d3ee'; // cyan for high gain
    if (pnl > 0) return '#10b981'; // emerald for gain
    if (pnl > -10) return '#f59e0b'; // amber for small loss
    return '#ef4444'; // red for big loss
  };

  const handleNodeHover = useCallback((ticker) => {
    setHoveredTicker(ticker);
  }, []);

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

  return (
    <div 
      ref={containerRef}
      className={`relative w-full rounded-2xl overflow-hidden bg-gradient-to-b from-gray-900 to-gray-950 border border-gray-800 ${
        isFullscreen ? 'h-screen fixed inset-0 z-50 rounded-none border-none' : 'h-[600px]'
      }`}
    >
      {/* Info Panel */}
      <div className="absolute top-4 left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-xl p-4 border border-gray-800 min-w-[200px]">
        {hoveredTicker ? (
          <div>
            <div className="text-white font-bold text-xl mb-1">{hoveredTicker}</div>
            {(() => {
              const node = nodes.find(n => n.ticker === hoveredTicker);
              return node ? (
                <div className={`text-lg font-semibold ${node.pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {node.pnl >= 0 ? '+' : ''}{node.pnl.toFixed(2)}%
                </div>
              ) : null;
            })()}
            <div className="text-gray-500 text-sm mt-2">
              {connections.filter(c => 
                c.ticker1 === hoveredTicker || c.ticker2 === hoveredTicker
              ).length} connections
            </div>
          </div>
        ) : (
          <div className="text-gray-500 text-sm">Hover over a planet to see details</div>
        )}
      </div>
      
      {/* Controls overlay */}
      <div className="absolute top-4 right-4 z-10 flex gap-2">
        <button
          onClick={() => setAutoRotate(!autoRotate)}
          className={`p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            autoRotate 
              ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-emerald-500/50'
          }`}
          title={autoRotate ? 'Pause Rotation' : 'Start Rotation'}
        >
          {autoRotate ? (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
              <rect x="6" y="4" width="4" height="16" rx="1" />
              <rect x="14" y="4" width="4" height="16" rx="1" />
            </svg>
          ) : (
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          )}
        </button>
        <button
          onClick={toggleFullscreen}
          className={`p-2 backdrop-blur rounded-lg border transition-all duration-300 ${
            isFullscreen 
              ? 'bg-purple-500/20 border-purple-500/50 text-purple-400' 
              : 'bg-gray-800/80 border-gray-700 text-gray-400 hover:border-purple-500/50'
          }`}
          title={isFullscreen ? 'Exit Fullscreen' : 'Enter Fullscreen'}
        >
          {isFullscreen ? (
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 9L4 4m0 0l5 5M4 4h5m11 11l-5 5m5-5v5m0-5h-5" />
            </svg>
          ) : (
            <Maximize2 className="w-5 h-5" />
          )}
        </button>
      </div>
      
      {/* Legend */}
      <div className="absolute bottom-4 left-4 z-10 bg-gray-900/80 backdrop-blur-xl rounded-xl p-4 border border-gray-800">
        <h4 className="text-white text-sm font-medium mb-3">Correlation Links</h4>
        <div className="space-y-2 text-xs">
          <div className="flex items-center gap-2">
            <span className="w-6 h-0.5 bg-red-500 rounded" />
            <span className="text-gray-400">High (&gt;70%)</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-6 h-0.5 bg-orange-500 rounded" />
            <span className="text-gray-400">Medium (40-69%)</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-6 h-0.5 bg-blue-500 rounded" />
            <span className="text-gray-400">Low (0-39%)</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-6 h-0.5 bg-emerald-500 rounded" />
            <span className="text-gray-400">Negative (&lt;0%)</span>
          </div>
        </div>
      </div>
      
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
            opacity = isConnectedToHover ? 0.9 : 0.05;
          } else {
            // Show all correlations, stronger ones more visible
            opacity = 0.3 + Math.abs(conn.correlation) * 0.5;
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
            onClick={onSelectStock}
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
    <div className="relative w-full h-[500px] rounded-2xl overflow-hidden bg-gradient-to-b from-gray-900 to-gray-950 border border-gray-800">
      {/* Fixed corner info panel */}
      <div className="absolute top-4 left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-xl p-4 border border-gray-800 min-w-[200px]">
        {hoveredCell ? (
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-white font-bold">{hoveredCell.ticker1}</span>
              <span className="text-gray-500">↔</span>
              <span className="text-white font-bold">{hoveredCell.ticker2}</span>
            </div>
            <div className="flex items-center gap-2">
              <span 
                className="text-2xl font-bold"
                style={{ color: hoveredCell.correlation >= 0 ? '#3b82f6' : '#10b981' }}
              >
                {(hoveredCell.correlation * 100).toFixed(0)}%
              </span>
              <span className="text-gray-500 text-sm">
                {hoveredCell.correlation >= 0.7 ? 'High' : 
                 hoveredCell.correlation >= 0.4 ? 'Medium' : 
                 hoveredCell.correlation >= 0 ? 'Low' : 'Negative'}
              </span>
            </div>
          </div>
        ) : (
          <div className="text-gray-500 text-sm">Hover over bars for details</div>
        )}
      </div>
      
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
// 3D WAVE FUNCTION VISUALIZATION - Surface Topology Style
// X = Flux Score, Z = Return, Y = Risk (Height)
// =============================================================================

// Calculate volatility from price history
function calculateVolatility(prices) {
  if (!prices || prices.length < 2) return 0.5;
  const returns = [];
  for (let i = 1; i < prices.length; i++) {
    returns.push((prices[i] - prices[i-1]) / prices[i-1]);
  }
  const mean = returns.reduce((a, b) => a + b, 0) / returns.length;
  const variance = returns.reduce((a, b) => a + Math.pow(b - mean, 2), 0) / returns.length;
  const volatility = Math.sqrt(variance) * Math.sqrt(252); // Annualized
  return Math.min(Math.max(volatility, 0), 1); // Normalize to 0-1
}

// Calculate 1-year return from price history
function calculateReturn(prices) {
  if (!prices || prices.length < 2) return 0;
  const startPrice = prices[0];
  const endPrice = prices[prices.length - 1];
  const return_ = (endPrice - startPrice) / startPrice;
  return Math.max(-1, Math.min(1, return_)); // Clamp to -1 to 1
}

// Risk Peak component - cone representing risk level
function RiskPeak({ stock, x, z, isSelected, onClick, hovered, onHover }) {
  const meshRef = useRef();
  
  // Height represents risk level (volatility)
  const height = Math.max(0.2, stock.risk * 4);
  const baseSize = Math.max(0.3, Math.min(0.8, stock.fluxScore * 0.8));
  
  // Color based on flux score
  const getColor = () => {
    if (stock.fluxScore > 0.75) return '#fbbf24'; // Gold
    if (stock.fluxScore > 0.6) return '#22d3ee'; // Cyan
    if (stock.fluxScore > 0.45) return '#3b82f6'; // Blue
    if (stock.fluxScore > 0.3) return '#8b5cf6'; // Purple
    return '#ef4444'; // Red
  };
  
  const color = getColor();
  
  useFrame((state) => {
    if (meshRef.current) {
      // Pulsing effect based on risk
      const pulse = 1 + Math.sin(state.clock.elapsedTime * 3 + stock.risk * 10) * 0.1;
      meshRef.current.scale.set(1, pulse, 1);
    }
  });

  return (
    <group position={[x, height / 2, z]}>
      {/* Risk peak - cone */}
      <mesh 
        ref={meshRef}
        onClick={onClick}
        onPointerOver={() => onHover(true)}
        onPointerOut={() => onHover(false)}
      >
        <coneGeometry args={[baseSize, height, 8]} />
        <meshStandardMaterial 
          color={color}
          emissive={color}
          emissiveIntensity={0.3}
          roughness={0.4}
          metalness={0.6}
          transparent
          opacity={0.9}
        />
      </mesh>
      
      {/* Base glow */}
      <mesh position={[0, -height / 2 + 0.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[baseSize * 1.5, 32]} />
        <meshBasicMaterial 
          color={color} 
          transparent 
          opacity={0.2}
        />
      </mesh>
      
      {/* Selection/hover indicator */}
      {(isSelected || hovered) && (
        <mesh position={[0, height / 2 + 0.2, 0]}>
          <sphereGeometry args={[0.1, 8, 8]} />
          <meshBasicMaterial color="#ffffff" />
        </mesh>
      )}
      
      {/* Label on hover */}
      {(isSelected || hovered) && (
        <Html distanceFactor={8} position={[0, height / 2 + 0.5, 0]}>
          <div className="bg-slate-900/95 border border-slate-700 rounded-lg px-3 py-2 whitespace-nowrap pointer-events-none">
            <div className="text-emerald-400 font-bold">{stock.ticker}</div>
            <div className="text-slate-400 text-xs">Risk: {(stock.risk * 100).toFixed(1)}%</div>
            <div className="text-amber-400 text-xs">Flux: {(stock.fluxScore * 100).toFixed(0)}</div>
          </div>
        </Html>
      )}
    </group>
  );
}

// Risk Surface - clean heatmap-style surface
function RiskSurface({ stocks }) {
  const meshRef = useRef();
  
  // Create a smooth surface with proper colors based on risk
  const { geometry, colors } = useMemo(() => {
    const geo = new THREE.PlaneGeometry(12, 10, 48, 40);
    const positions = geo.attributes.position.array;
    const cols = [];
    const colorObj = new THREE.Color();
    
    for (let i = 0; i < positions.length; i += 3) {
      const x = positions[i];
      const z = positions[i + 1];
      let y = 0;
      let totalRisk = 0;
      
      // Influence from each stock - Gaussian distribution
      stocks.forEach(stock => {
        const stockX = (stock.fluxScore - 0.5) * 10;
        const stockZ = stock.return_ * 5;
        const dist = Math.sqrt((x - stockX) ** 2 + (z - stockZ) ** 2);
        const influence = Math.exp(-dist * 0.6) * stock.risk;
        y += influence * 1.2;
        totalRisk += influence;
      });
      
      positions[i + 2] = y;
      
      // Color based on risk level (low = green, med = yellow, high = red)
      const riskNorm = Math.min(totalRisk / 0.5, 1);
      if (riskNorm < 0.33) {
        colorObj.setHSL(0.35, 0.8, 0.3 + riskNorm * 0.3); // Green
      } else if (riskNorm < 0.66) {
        colorObj.setHSL(0.15, 0.8, 0.3 + (riskNorm - 0.33) * 0.3); // Yellow/Orange
      } else {
        colorObj.setHSL(0.0, 0.8, 0.3 + (riskNorm - 0.66) * 0.3); // Red
      }
      cols.push(colorObj.r, colorObj.g, colorObj.b);
    }
    
    geo.computeVertexNormals();
    geo.setAttribute('color', new THREE.Float32BufferAttribute(cols, 3));
    return { geometry: geo, colors: cols };
  }, [stocks]);

  return (
    <mesh ref={meshRef} geometry={geometry} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
      <meshStandardMaterial 
        vertexColors
        transparent
        opacity={0.4}
        roughness={0.8}
        metalness={0.2}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}

// 3D Axis Lines with labels
function AxisLines() {
  return (
    <group>
      {/* X Axis - Flux Score */}
      <Line
        points={[[-6, 0.01, 0], [6, 0.01, 0]]}
        color="#06b6d4"
        lineWidth={2}
      />
      {/* Z Axis - Return */}
      <Line
        points={[[0, 0.01, -5], [0, 0.01, 5]]}
        color="#10b981"
        lineWidth={2}
      />
      {/* Y Axis - Risk */}
      <Line
        points={[[0, 0, 0], [0, 4, 0]]}
        color="#f59e0b"
        lineWidth={2}
      />
      
      {/* X Axis markers */}
      {[-5, 0, 5].map(x => (
        <group key={`x-${x}`}>
          <mesh position={[x, 0.02, 0]}>
            <cylinderGeometry args={[0.03, 0.03, 0.1]} />
            <meshBasicMaterial color="#06b6d4" />
          </mesh>
          <Billboard position={[x, 0.15, 0.3]}>
            <Text fontSize={0.18} color="#06b6d4" anchorX="center">
              {x === -5 ? 'Low' : x === 0 ? 'Mid' : 'High'}
            </Text>
          </Billboard>
        </group>
      ))}
      
      {/* Z Axis markers */}
      {[-4, 0, 4].map(z => (
        <group key={`z-${z}`}>
          <mesh position={[0, 0.02, z]}>
            <cylinderGeometry args={[0.03, 0.03, 0.1]} />
            <meshBasicMaterial color="#10b981" />
          </mesh>
          <Billboard position={[0.3, 0.15, z]}>
            <Text fontSize={0.18} color="#10b981" anchorX="center">
              {z === -4 ? 'Loss' : z === 0 ? '0%' : 'Gain'}
            </Text>
          </Billboard>
        </group>
      ))}
      
      {/* Y Axis markers */}
      {[1, 2, 3].map(y => (
        <group key={`y-${y}`}>
          <mesh position={[0, y, 0]}>
            <sphereGeometry args={[0.05]} />
            <meshBasicMaterial color="#f59e0b" />
          </mesh>
          <Billboard position={[0.2, y, 0]}>
            <Text fontSize={0.15} color="#f59e0b" anchorX="left">
              {y === 3 ? 'High' : y === 1 ? 'Low' : ''}
            </Text>
          </Billboard>
        </group>
      ))}
    </group>
  );
}

function WaveFunction3D({ holdings }) {
  const [hoveredStock, setHoveredStock] = useState(null);
  const [selectedStock, setSelectedStock] = useState(null);
  const [autoRotate, setAutoRotate] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showSurface, setShowSurface] = useState(true);
  const [stockData, setStockData] = useState({});
  const [loading, setLoading] = useState(true);
  const containerRef = useRef();
  
  // Fetch real data for all holdings
  useEffect(() => {
    if (!holdings?.length) return;
    
    const fetchData = async () => {
      setLoading(true);
      const data = {};
      
      await Promise.all(holdings.map(async (h) => {
        try {
          // Fetch flux score
          const fluxRes = await stockService.getFluxScore(h.ticker);
          const fluxScore = fluxRes.data?.flux_score || 50;
          
          // Fetch 1-year history for volatility and return
          const historyRes = await stockService.getHistory(h.ticker, '1y');
          const prices = historyRes.data?.data?.map(d => d.close) || [];
          
          const risk = calculateVolatility(prices);
          const return_ = calculateReturn(prices);
          
          data[h.ticker] = {
            fluxScore: fluxScore / 100,
            risk,
            return_
          };
        } catch (err) {
          console.error(`Error fetching data for ${h.ticker}:`, err);
          // Fallback values
          data[h.ticker] = {
            fluxScore: 0.5,
            risk: 0.3,
            return_: h.pnl_percent / 100
          };
        }
      }));
      
      setStockData(data);
      setLoading(false);
    };
    
    fetchData();
  }, [holdings]);
  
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
  
  // Position stocks: X=FluxScore, Z=Return, Y=Risk (height of cone)
  const stocks = useMemo(() => {
    if (!holdings?.length) return [];
    
    return holdings.map((h) => {
      const data = stockData[h.ticker] || { risk: 0.3, return_: 0, fluxScore: 0.5 };
      
      return {
        ticker: h.ticker,
        x: (data.fluxScore - 0.5) * 10, // X = Flux Score (quality)
        z: data.return_ * 5, // Z = Return
        risk: data.risk,
        return_: data.return_,
        fluxScore: data.fluxScore
      };
    });
  }, [holdings, stockData]);

  // Calculate metrics
  const metrics = useMemo(() => {
    if (!stocks.length) return { avgRisk: 0, maxRisk: 0, minRisk: 0, highRiskCount: 0 };
    const risks = stocks.map(s => s.risk);
    const avgRisk = risks.reduce((a, b) => a + b, 0) / risks.length;
    const maxRisk = Math.max(...risks);
    const minRisk = Math.min(...risks);
    const highRiskCount = stocks.filter(s => s.risk >= 0.5).length;
    return { avgRisk, maxRisk, minRisk, highRiskCount };
  }, [stocks]);
  
  return (
    <div className="w-full">
      {/* Controls */}
      <div className="flex flex-wrap gap-3 mb-4 p-4 bg-slate-900/50 rounded-xl border border-slate-800">
        <label className="flex items-center gap-2 cursor-pointer">
          <input 
            type="checkbox" 
            checked={showSurface}
            onChange={(e) => setShowSurface(e.target.checked)}
            className="w-4 h-4 rounded border-slate-600 text-emerald-500 focus:ring-emerald-500"
          />
          <span className="text-slate-300 text-sm">Show Risk Surface</span>
        </label>
        
        <button
          onClick={() => setAutoRotate(!autoRotate)}
          className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
            autoRotate 
              ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/50' 
              : 'bg-slate-800 text-slate-300 border border-slate-700 hover:bg-slate-700'
          }`}
        >
          {autoRotate ? 'Stop Rotation' : 'Auto Rotate'}
        </button>

        <button
          onClick={toggleFullscreen}
          className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm rounded-lg transition-colors border border-slate-700"
        >
          {isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
        </button>

        {selectedStock && (
          <button
            onClick={() => setSelectedStock(null)}
            className="ml-auto px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm rounded-lg transition-colors"
          >
            Clear Selection
          </button>
        )}
      </div>

      {/* 3D Canvas Container */}
      <div 
        ref={containerRef}
        className={`relative rounded-xl overflow-hidden border border-slate-800 ${
          isFullscreen ? 'h-screen fixed inset-0 z-50' : 'h-[600px]'
        }`}
      >
        {/* Loading Overlay */}
        {loading && (
          <div className="absolute inset-0 z-20 bg-gray-950/80 flex items-center justify-center">
            <div className="flex items-center gap-3 text-gray-400">
              <Loader2 className="w-6 h-6 animate-spin" />
              <span>Loading risk metrics...</span>
            </div>
          </div>
        )}

        {/* Info Panel */}
        <div className="absolute top-4 left-4 z-10 bg-slate-900/90 backdrop-blur-xl rounded-xl p-4 border border-slate-800 min-w-[200px]">
          {selectedStock ? (
            <div>
              <div className="flex items-center gap-2 mb-3">
                <span className="text-white font-bold text-xl">{selectedStock.ticker}</span>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-400">
                  Selected
                </span>
              </div>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-slate-500">Risk:</span>
                  <span className="text-amber-400 font-mono">{(selectedStock.risk * 100).toFixed(1)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Return:</span>
                  <span className={selectedStock.return_ >= 0 ? 'text-emerald-400 font-mono' : 'text-red-400 font-mono'}>
                    {(selectedStock.return_ * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Flux Score:</span>
                  <span className="text-cyan-400 font-mono">{(selectedStock.fluxScore * 100).toFixed(0)}</span>
                </div>
              </div>
            </div>
          ) : hoveredStock ? (
            <div>
              <div className="text-white font-bold text-xl mb-2">{hoveredStock.ticker}</div>
              <div className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-500">Risk (Height):</span>
                  <span className="text-amber-400">{(hoveredStock.risk * 100).toFixed(1)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Flux (X):</span>
                  <span className="text-cyan-400">{(hoveredStock.fluxScore * 100).toFixed(0)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Return (Z):</span>
                  <span className={hoveredStock.return_ >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                    {(hoveredStock.return_ * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div>
              <div className="text-slate-400 text-sm mb-3">Risk Topology</div>
              <div className="space-y-2 text-xs text-slate-500">
                <div>• Peak Height = Risk level</div>
                <div>• X Position = Flux Score (quality)</div>
                <div>• Z Position = Annual Return</div>
              </div>
            </div>
          )}
        </div>
        
        <Canvas camera={{ position: [8, 6, 8], fov: 50 }}>
          <color attach="background" args={['#020617']} />
          
          <ambientLight intensity={0.5} />
          <pointLight position={[10, 10, 10]} intensity={1} />
          <pointLight position={[-10, 5, -10]} intensity={0.5} color="#f59e0b" />
          
          <Stars radius={100} depth={50} count={300} factor={4} saturation={0} fade speed={1} />
          
          {/* Grid floor */}
          <gridHelper args={[12, 24, '#334155', '#1e293b']} position={[0, 0, 0]} />
          
          {/* 3D Axis Lines */}
          <AxisLines />
          
          {/* Risk surface - now with vertex colors */}
          {showSurface && <RiskSurface stocks={stocks} />}
          
          {/* Risk peaks for each stock */}
          {stocks.map((stock) => (
            <RiskPeak
              key={stock.ticker}
              stock={stock}
              x={stock.x}
              z={stock.z}
              isSelected={selectedStock?.ticker === stock.ticker}
              onClick={() => setSelectedStock(selectedStock?.ticker === stock.ticker ? null : stock)}
              hovered={hoveredStock?.ticker === stock.ticker}
              onHover={(isHovered) => setHoveredStock(isHovered ? stock : null)}
            />
          ))}
          
          <OrbitControls 
            enablePan={true}
            enableZoom={true}
            enableRotate={true}
            autoRotate={autoRotate}
            autoRotateSpeed={0.3}
            minDistance={5}
            maxDistance={20}
          />
          
          <EffectComposer>
            <Bloom intensity={1.0} luminanceThreshold={0.3} />
            <ChromaticAberration offset={[0.0005, 0.0005]} />
          </EffectComposer>
        </Canvas>

        {/* FIXED AXIS LABELS - DOM Overlays (never rotate) */}
        {/* X-axis label - Flux Score */}
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-10 pointer-events-none">
          <div className="bg-slate-900/80 backdrop-blur px-3 py-1.5 rounded-lg border border-slate-700">
            <span className="text-cyan-400 text-sm font-bold">Flux Score (X) →</span>
          </div>
        </div>

        {/* Z-axis label - Return */}
        <div className="absolute bottom-8 right-4 z-10 pointer-events-none">
          <div className="bg-slate-900/80 backdrop-blur px-3 py-1.5 rounded-lg border border-slate-700">
            <span className="text-emerald-400 text-sm font-bold">Return (Z) →</span>
          </div>
        </div>

        {/* Y-axis label - Risk */}
        <div className="absolute top-1/2 left-4 -translate-y-1/2 z-10 pointer-events-none">
          <div className="bg-slate-900/80 backdrop-blur px-3 py-1.5 rounded-lg border border-slate-700">
            <span className="text-amber-400 text-sm font-bold">Risk (Y) ↑</span>
          </div>
        </div>
      </div>

      {/* Portfolio Risk Summary */}
      <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-slate-900/50 rounded-lg p-3 border border-slate-800">
          <p className="text-xs text-slate-500">Avg Risk</p>
          <p className="text-xl font-bold text-amber-400">{(metrics.avgRisk * 100).toFixed(1)}%</p>
        </div>
        <div className="bg-slate-900/50 rounded-lg p-3 border border-slate-800">
          <p className="text-xs text-slate-500">Highest Risk</p>
          <p className="text-xl font-bold text-red-400">{(metrics.maxRisk * 100).toFixed(1)}%</p>
        </div>
        <div className="bg-slate-900/50 rounded-lg p-3 border border-slate-800">
          <p className="text-xs text-slate-500">Lowest Risk</p>
          <p className="text-xl font-bold text-emerald-400">{(metrics.minRisk * 100).toFixed(1)}%</p>
        </div>
        <div className="bg-slate-900/50 rounded-lg p-3 border border-slate-800">
          <p className="text-xs text-slate-500">High Risk Assets</p>
          <p className="text-xl font-bold text-orange-400">{metrics.highRiskCount}</p>
        </div>
      </div>

      {/* Legend */}
      <div className="mt-4 bg-slate-900/50 rounded-lg p-4 border border-slate-800">
        <div className="text-sm text-slate-400 mb-3">Risk Visualization Guide</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div className="text-slate-300">
            <span className="text-amber-400 font-semibold">Peak Height</span> = Risk/Volatility level
          </div>
          <div className="text-slate-300">
            <span className="text-cyan-400 font-semibold">X Position</span> = FluxScore (quality)
          </div>
          <div className="text-slate-300">
            <span className="text-emerald-400 font-semibold">Z Position</span> = Annual Return
          </div>
        </div>
        <p className="text-xs text-slate-500 mt-3">
          The risk surface shows portfolio-wide risk distribution. Taller peaks indicate higher individual stock risk. 
          The wireframe surface represents cumulative risk exposure across the portfolio landscape.
        </p>
      </div>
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
    
    // Find negative correlations (diversification)
    const negCorr = correlations
      .filter(c => c.correlation < 0 && c.ticker1 !== c.ticker2)
      .sort((a, b) => a.correlation - b.correlation)
      .slice(0, 2);
    
    if (negCorr.length > 0) {
      result.push({
        type: 'success',
        icon: Target,
        title: t('fluxfield.diversificationTitle'),
        description: negCorr.map(c => 
          `${c.ticker1}-${c.ticker2} (${(c.correlation * 100).toFixed(0)}%)`
        ).join(', '),
        detail: t('fluxfield.diversificationDetail')
      });
    }
    
    // Check for concentrated sectors
    const sectors = holdings.reduce((acc, h) => {
      acc[h.sector] = (acc[h.sector] || 0) + h.value;
      return acc;
    }, {});
    
    const totalValue = holdings.reduce((sum, h) => sum + h.value, 0);
    const maxSector = Object.entries(sectors).sort((a, b) => b[1] - a[1])[0];
    
    if (maxSector && maxSector[1] / totalValue > 0.4) {
      result.push({
        type: 'info',
        icon: Info,
        title: t('fluxfield.sectorConcentrationTitle'),
        description: `${maxSector[0]} (${((maxSector[1] / totalValue) * 100).toFixed(0)}%)`,
        detail: t('fluxfield.sectorConcentrationDetail')
      });
    }
    
    return result;
  }, [correlations, holdings, t]);
  
  if (!insights.length) return null;
  
  return (
    <div className="bg-slate-900/50 rounded-xl p-6 border border-slate-800">
      <h3 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
        <Zap className="w-5 h-5 text-amber-400" />
        {t('fluxfield.insightsTitle')}
      </h3>
      
      <div className="space-y-4">
        {insights.map((insight, idx) => {
          const Icon = insight.icon;
          return (
            <div 
              key={idx}
              className={`p-4 rounded-lg border ${
                insight.type === 'warning' ? 'bg-red-500/10 border-red-500/30' :
                insight.type === 'success' ? 'bg-emerald-500/10 border-emerald-500/30' :
                'bg-blue-500/10 border-blue-500/30'
              }`}
            >
              <div className="flex items-start gap-3">
                <Icon className={`w-5 h-5 mt-0.5 ${
                  insight.type === 'warning' ? 'text-red-400' :
                  insight.type === 'success' ? 'text-emerald-400' :
                  'text-blue-400'
                }`} />
                <div>
                  <h4 className="text-white font-medium">{insight.title}</h4>
                  <p className="text-slate-400 text-sm mt-1">{insight.description}</p>
                  <p className="text-slate-500 text-xs mt-2">{insight.detail}</p>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// =============================================================================
// MAIN FLUX FIELD PAGE
// =============================================================================

export default function FluxField() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const navigate = useNavigate();
  
  const [activeView, setActiveView] = useState('constellation'); // constellation, matrix, wave
  const [holdings, setHoldings] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Fetch portfolio data
  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        
        // Try to fetch real portfolio, fallback to demo
        let portfolioData;
        try {
          const res = await portfolioService.getPortfolio();
          portfolioData = res.data;
        } catch {
          portfolioData = DEMO_PORTFOLIO;
        }
        
        // Fetch correlations
        let correlationData = [];
        try {
          const corrRes = await analysisService.getCorrelations();
          correlationData = corrRes.data?.correlations || [];
        } catch (err) {
          console.log('Correlations not available');
        }
        
        setHoldings(portfolioData.holdings || []);
        setCorrelations(correlationData);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };
    
    fetchData();
  }, []);

  const handleSelectStock = (ticker) => {
    if (ticker) {
      navigate(`/stock/${ticker}`);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">
        <Navbar />
        <div className="flex items-center justify-center h-[calc(100vh-64px)]">
          <div className="flex items-center gap-3 text-slate-400">
            <Loader2 className="w-6 h-6 animate-spin" />
            <span>Loading Flux Field...</span>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">
        <Navbar />
        <div className="flex items-center justify-center h-[calc(100vh-64px)]">
          <div className="text-red-400">Error: {error}</div>
        </div>
      </div>
    );
  }

  const tickers = [...new Set(holdings.map(h => h.ticker))];

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950">
      <Navbar />
      
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-white mb-2 flex items-center gap-3">
            <Orbit className="w-8 h-8 text-cyan-400" />
            {t('fluxfield.title')}
          </h1>
          <p className="text-slate-400">{t('fluxfield.subtitle')}</p>
        </div>

        {/* View Toggle */}
        <div className="flex flex-wrap gap-2 mb-6">
          <button
            onClick={() => setActiveView('constellation')}
            className={`px-4 py-2 rounded-lg flex items-center gap-2 transition-all ${
              activeView === 'constellation'
                ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/50'
                : 'bg-slate-800/50 text-slate-400 border border-slate-700 hover:bg-slate-800'
            }`}
          >
            <Network className="w-4 h-4" />
            {t('fluxfield.constellation')}
          </button>
          <button
            onClick={() => setActiveView('matrix')}
            className={`px-4 py-2 rounded-lg flex items-center gap-2 transition-all ${
              activeView === 'matrix'
                ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/50'
                : 'bg-slate-800/50 text-slate-400 border border-slate-700 hover:bg-slate-800'
            }`}
          >
            <Activity className="w-4 h-4" />
            {t('fluxfield.matrix')}
          </button>
          <button
            onClick={() => setActiveView('wave')}
            className={`px-4 py-2 rounded-lg flex items-center gap-2 transition-all ${
              activeView === 'wave'
                ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/50'
                : 'bg-slate-800/50 text-slate-400 border border-slate-700 hover:bg-slate-800'
            }`}
          >
            <TrendingUp className="w-4 h-4" />
            {t('fluxfield.wave')}
          </button>
        </div>

        {/* Main Content */}
        <div className="space-y-6">
          {activeView === 'constellation' && (
            <ConstellationView 
              holdings={holdings} 
              correlations={correlations}
              onSelectStock={handleSelectStock}
            />
          )}
          
          {activeView === 'matrix' && (
            <CorrelationMatrix3D 
              correlations={correlations}
              tickers={tickers}
              t={t}
            />
          )}
          
          {activeView === 'wave' && (
            <WaveFunction3D holdings={holdings} />
          )}

          {/* Insights */}
          <CorrelationInsights 
            holdings={holdings}
            correlations={correlations}
            t={t}
          />
        </div>
      </div>
    </div>
  );
}

import { useNavigate } from 'react-router-dom';
