'use strict';

function isValidIpv4(value) {
  if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(value || '')) {
    return false;
  }
  const octets = value.split('.').map((part) => Number(part));
  if (!octets.every((number) => Number.isInteger(number) && number >= 0 && number <= 255)) {
    return false;
  }

  const [first, second] = octets;
  return !(
    first === 10 ||
    first === 127 ||
    first === 0 ||
    first >= 224 ||
    (first === 100 && second >= 64 && second <= 127) ||
    (first === 169 && second === 254) ||
    (first === 172 && second >= 16 && second <= 31) ||
    (first === 192 && second === 168)
  );
}

function isAllowedSignalingPort(value) {
  return [49100, 49200].includes(value);
}

function toEc2PublicDns(ipv4) {
  return `ec2-${ipv4.replace(/\./g, '-')}.eu-north-1.compute.amazonaws.com`;
}

function parseSignalingPath(uri) {
  const parts = (uri || '').split('/').filter(Boolean);
  if (parts[0] !== 'signaling' || parts.length < 3) {
    return null;
  }

  const targetServer = decodeURIComponent(parts[1]);
  const targetPort = Number(decodeURIComponent(parts[2]));
  const upstreamPath = `/${parts.slice(3).join('/') || ''}`;

  return { targetServer, targetPort, upstreamPath };
}

exports.handler = (event, _context, callback) => {
  const request = event.Records[0].cf.request;
  const target = parseSignalingPath(request.uri);
  const targetServer = target ? target.targetServer : '';
  const targetPort = target ? target.targetPort : 0;

  if (!isValidIpv4(targetServer) || !isAllowedSignalingPort(targetPort)) {
    callback(null, {
      status: '400',
      statusDescription: 'Bad Request',
      body: 'Invalid signaling target',
    });
    return;
  }

  request.origin = {
    custom: {
      domainName: toEc2PublicDns(targetServer),
      port: targetPort,
      protocol: 'http',
      path: '',
      sslProtocols: ['TLSv1.2'],
      readTimeout: 60,
      keepaliveTimeout: 5,
      customHeaders: {},
    },
  };
  request.headers.host = [{ key: 'Host', value: toEc2PublicDns(targetServer) }];
  request.uri = target.upstreamPath;

  callback(null, request);
};
