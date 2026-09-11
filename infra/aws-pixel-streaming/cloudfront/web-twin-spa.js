function handler(event) {
  var request = event.request;
  var uri = request.uri;

  if (uri === '/web-twin' || uri === '/web-twin/') {
    request.uri = '/web-twin/index.html';
  }

  return request;
}
