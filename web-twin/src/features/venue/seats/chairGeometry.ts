import chairDownJson from './data/chair_down.json';

import * as THREE from 'three';

type ChairMeshJson = {
  triangleCount: number;
  positions: number[];
  normals: number[];
  colors: number[];
};

type ChairDownFile = {
  orange: ChairMeshJson;
  white: ChairMeshJson;
};

const FILE = chairDownJson as ChairDownFile;

function geometryFrom(mesh: ChairMeshJson): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(mesh.positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(mesh.normals, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(mesh.colors, 3));
  geometry.computeBoundingSphere();
  return geometry;
}

export function createChairGeometries(): { orange: THREE.BufferGeometry; white: THREE.BufferGeometry } {
  return {
    orange: geometryFrom(FILE.orange),
    white: geometryFrom(FILE.white),
  };
}

export function createChairMaterial(): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    vertexColors: true,
    roughness: 0.3,
    metalness: 0.04,
  });
}
