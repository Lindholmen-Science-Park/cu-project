import cameraLayerSource from '../../../../kit-app-template-main/source/data/scenes/sublayers/camera_layer.usda?raw';

export type VenueCamera = {
  id: string;
  serial: string;
  sourceReference: string;
  worldX: number;
  worldY: number;
  worldZ: number;
  yawDeg: number;
  pitchDeg: number;
  longitude: number;
  latitude: number;
};

const PROVISIONAL_CAMERA_IDENTITIES: Record<string, { id: string; serial: string; sourceReference: string }> = {
  camera_vip_entrance: {
    id: 'ticket-office',
    serial: 'B8A44F2106D0',
    sourceReference: 'confirmed-ticket-office',
  },
  camera_main_entrance_exit: {
    id: 'lobby',
    serial: 'B8A44F0B1DE3',
    sourceReference: 'confirmed-lobby',
  },
  camera_main_entrance_entry: {
    id: 'lobby-other-doors',
    serial: 'B8A44F0BD6E8',
    sourceReference: 'confirmed-lobby-other-doors',
  },
};

function metadata(block: string, key: string): string {
  return new RegExp(`string ${key} = "([^"]+)"`).exec(block)?.[1] ?? '';
}

function parseVenueCameras(source: string): VenueCamera[] {
  const starts = [...source.matchAll(/def Camera "([^"]+)"/g)];
  return starts.flatMap((match, index) => {
    const block = source.slice(match.index, starts[index + 1]?.index ?? source.length);
    const provisional = PROVISIONAL_CAMERA_IDENTITIES[match[1]];
    const serial = metadata(block, 'deviceSerial') || provisional?.serial;
    if (!serial) return [];
    const translate = /double3 xformOp:translate = \(([^)]+)\)/.exec(block)?.[1].split(',').map(Number);
    const rotate = /double3 xformOp:rotateYXZ = \(([^)]+)\)/.exec(block)?.[1].split(',').map(Number);
    const wgs84 = /WGS84\s+(-?[\d.]+),\s*(-?[\d.]+)/.exec(metadata(block, 'description'));
    if (!translate || translate.length !== 3 || !rotate || rotate.length !== 3 || !wgs84) {
      throw new Error(`Invalid venue camera definition: ${match[1]}`);
    }
    return [{
      id: metadata(block, 'publicCameraId') || provisional?.id || match[1].replace('camera_', '').replace(/_/g, '-'),
      serial,
      sourceReference: metadata(block, 'sourceReference') || provisional?.sourceReference || '',
      worldX: translate[0],
      worldY: translate[1],
      worldZ: translate[2],
      pitchDeg: rotate[0],
      yawDeg: rotate[1],
      latitude: Number(wgs84[1]),
      longitude: Number(wgs84[2]),
    }];
  });
}

export const VENUE_CAMERAS = parseVenueCameras(cameraLayerSource);
