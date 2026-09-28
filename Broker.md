
Anton Grönvall
Attachments
Sep 8, 2026, 3:11 PM (10 days ago)
to me, Johan

Hello! We have 1 camera left to mount by the Foajé but these 7 new devices are currently live and should be publishing onto our broker, but I cannot validate since I cant replicate your tunnel.

Just connected cameras up to our broker. Here is information and useful context:
Use ref images for homography transformation.
Subscribe to # (wildcard) topic and analyze all the new additional classes and data, data will only present when generated so having a wildcard consuming data to analyze over a period of time is very useful.
Sound pressure level will be publicized over a new topic since this uses the built in MQTT broker in the axis devices. It should contain the hostname/serialnumber so map these together with this info.
We should try to get Fred from axis to build this into the DataQ app we use with more granular useful data.
Right now sound pressure level is published every 1 minute with a "low/max/current" db level, so saving all these levels is trivial and I am not very good with sound but there should be a way to map this based on distance of humans seen in the camera.
If homography dont correctly u should be able to back engineer mounting positions of camera placement for a aproximation of its placement so u know the distance between eventual sound sources and the camera with the built in acoustic sensor.
Below is a list of events that camera can generate, I will check with fred if these can be made available over existing dataQ topic or if we have to use built in broker and create our own "true/false" conidition to listen on this when generated.

Examples
This is the tracker it publishes new positions every 1 sec for active object ( moving ) and every 2 sec for idle objects.
dataq/trackerdataq/tracker/E827251337F8
{"class":"Car","confidence":61,"age":6595.8,"distance":143,"directions":9,"x":43,"y":272,"w":442,"h":639,"cx":264,"cy":911,"dx":128,"dy":359,"bx":136,"by":552,"timestamp":1769589437004,"birth":1769582841182,"idle":191.798,"maxIdle":2630.4,"speed":0,"maxSpeed":103,"id":"627284","active":true,"color":"Gray","serial":"E827251337F8"}

This is the paths string that batches all the data after object is lost and summarizes the path.
dataq/path
{"id":"503538","serial":"E827251337F8","class":"Car","timestamp":1769589487073,"path":[{"x":865.00,"y":501.00},{"x":867.00,"y":502.00},{"x":867.00,"y":499.00},{"x":864.00,"y":502.00},{"x":867.00,"y":499.00},{"x":866.00,"y":500.00},{"x":867.00,"y":499.00},{"x":866.00,"y":501.00},{"x":866.00,"y":503.00},{"x":865.00,"y":501.00},{"x":864.00,"y":504.00},{"x":864.00,"y":510.00},{"x":863.00,"y":504.00},{"x":864.00,"y":506.00},{"x":866.00,"y":501.00},{"x":865.00,"y":504.00},{"x":866.00,"y":505.00},{"x":866.00,"y":502.00},{"x":867.00,"y":504.00},{"x":867.00,"y":503.00},{"x":866.00,"y":506.00},{"x":866.00,"y":502.00},{"x":866.00,"y":503.00},{"x":865.00,"y":503.00},{"x":866.00,"y":504.00},{"x":864.00,"y":502.00},{"x":867.00,"y":501.00},{"x":865.00,"y":501.00},{"x":866.00,"y":500.00},{"x":864.00,"y":502.00},{"x":863.00,"y":503.00},{"x":865.00,"y":503.00},{"x":866.00,"y":504.00},{"x":866.00,"y":502.00},{"x":866.00,"y":503.00},{"x":865.00,"y":502.00},{"x":866.00,"y":504.00},{"x":864.00,"y":504.00},{"x":867.00,"y":504.00},{"x":866.00,"y":504.00},{"x":864.00,"y":503.00},{"x":866.00,"y":503.00},{"x":866.00,"y":501.00},{"x":865.00,"y":501.00},{"x":866.00,"y":500.00},{"x":865.00,"y":501.00},{"x":866.00,"y":505.00},{"x":866.00,"y":500.00},{"x":866.00,"y":502.00},{"x":866.00,"y":504.00},{"x":866.00,"y":502.00},{"x":867.00,"y":502.00},{"x":866.00,"y":501.00},{"x":865.00,"y":501.00},{"x":865.00,"y":502.00},{"x":864.00,"y":503.00},{"x":864.00,"y":501.00},{"x":865.00,"y":502.00},{"x":864.00,"y":502.00},{"x":864.00,"y":504.00},{"x":865.00,"y":504.00},{"x":865.00,"y":499.00},{"x":866.00,"y":499.00},{"x":865.00,"y":500.00},{"x":865.00,"y":503.00},{"x":864.00,"y":504.00},{"x":865.00,"y":502.00},{"x":865.00,"y":503.00},{"x":866.00,"y":501.00},{"x":866.00,"y":498.00},{"x":864.00,"y":504.00},{"x":865.00,"y":503.00},{"x":867.00,"y":503.00},{"x":865.00,"y":500.00},{"x":865.00,"y":502.00},{"x":867.00,"y":501.00},{"x":865.00,"y":501.00},{"x":865.00,"y":502.00},{"x":865.00,"y":504.00},{"x":863.00,"y":501.00},{"x":869.00,"y":500.00},{"x":867.00,"y":498.00},{"x":869.00,"y":499.00},{"x":868.00,"y":501.00},{"x":867.00,"y":499.00},{"x":869.00,"y":498.00},{"x":868.00,"y":500.00},{"x":866.00,"y":499.00},{"x":866.00,"y":501.00},{"x":868.00,"y":501.00},{"x":867.00,"y":502.00},{"x":867.00,"y":499.00},{"x":869.00,"y":501.00},{"x":865.00,"y":503.00},{"x":866.00,"y":501.00},{"x":868.00,"y":503.00},{"x":869.00,"y":501.00},{"x":868.00,"y":503.00},{"x":868.00,"y":502.00},{"x":866.00,"y":502.00},{"x":866.00,"y":501.00},{"x":867.00,"y":502.00},{"x":867.00,"y":501.00},{"x":867.00,"y":503.00},{"x":868.00,"y":503.00},{"x":866.00,"y":502.00},{"x":868.00,"y":503.00},{"x":868.00,"y":502.00},{"x":868.00,"y":501.00},{"x":868.00,"y":499.00},{"x":867.00,"y":501.00},{"x":869.00,"y":503.00},{"x":867.00,"y":500.00},{"x":867.00,"y":501.00},{"x":865.00,"y":504.00},{"x":865.00,"y":505.00},{"x":867.00,"y":504.00},{"x":866.00,"y":503.00},{"x":868.00,"y":503.00},{"x":868.00,"y":500.00},{"x":866.00,"y":503.00},{"x":867.00,"y":503.00},{"x":867.00,"y":501.00},{"x":865.00,"y":500.00},{"x":867.00,"y":502.00},{"x":866.00,"y":503.00},{"x":867.00,"y":503.00},{"x":866.00,"y":504.00},{"x":864.00,"y":502.00},{"x":863.00,"y":501.00},{"x":866.00,"y":503.00},{"x":863.00,"y":502.00},{"x":864.00,"y":502.00},{"x":866.00,"y":501.00},{"x":864.00,"y":502.00},{"x":865.00,"y":502.00},{"x":865.00,"y":504.00},{"x":866.00,"y":504.00},{"x":865.00,"y":503.00},{"x":864.00,"y":500.00},{"x":866.00,"y":503.00},{"x":867.00,"y":498.00},{"x":865.00,"y":501.00},{"x":868.00,"y":502.00},{"x":864.00,"y":502.00},{"x":867.00,"y":502.00},{"x":868.00,"y":503.00},{"x":866.00,"y":502.00},{"x":866.00,"y":501.00},{"x":867.00,"y":503.00},{"x":865.00,"y":504.00},{"x":865.00,"y":505.00},{"x":865.00,"y":504.00},{"x":866.00,"y":509.00},{"x":864.00,"y":505.00},{"x":865.00,"y":505.00},{"x":864.00,"y":506.00},{"x":864.00,"y":504.00},{"x":864.00,"y":505.00},{"x":865.00,"y":503.00},{"x":866.00,"y":504.00},{"x":866.00,"y":503.00},{"x":864.00,"y":504.00},{"x":867.00,"y":504.00},{"x":867.00,"y":503.00},{"x":869.00,"y":504.00},{"x":866.00,"y":504.00},{"x":867.00,"y":504.00},{"x":866.00,"y":504.00},{"x":868.00,"y":504.00},{"x":868.00,"y":502.00},{"x":868.00,"y":504.00},{"x":868.00,"y":503.00},{"x":867.00,"y":504.00},{"x":863.00,"y":504.00},{"x":866.00,"y":503.00},{"x":867.00,"y":502.00},{"x":867.00,"y":505.00},{"x":865.00,"y":504.00},{"x":867.00,"y":501.00}]}

  Hej,
I also include Aki Kossi here so he can verify sourceradress is correct.
  det är klienten på er server som initierar trafik till vår MQTT-broker i RUT200.

  Öppna enligt nedan:

  - Källa (initierar): <SERVER_IP> (eller ert aktuella serversubnät)
  - Destination: 10.2.201.10
  - Protokoll/port: TCP 1883 (MQTT)
  - Riktning: från källa (10.1.116.198) till 10.2.201.10 (returtrafik stateful)

  Tjänsten ligger på själva routern (ingen port-forward till intern host behövs).

Source adressen vet jag inte men jag fick denna info ifrån killen som sitter på den servern så jag kan anta att adressen är sourcen i den info han skickat:
PS C:\WINDOWS\system32> Test-NetConnection 10.2.201.10 -Port 1883
WARNING: TCP connect to (10.2.201.10 : 1883) failed 
ComputerName           : 10.2.201.10
RemoteAddress          : 10.2.201.10
RemotePort             : 1883
InterfaceAlias         : Ethernet0
SourceAddress          : 10.1.116.198
PingSucceeded          : True
PingReplyDetails (RTT) : 2 ms
TcpTestSucceeded       : False

Hi!
I am waiting for intraservice now to see if they can get the nat properly configured and also run some tests but I doubt they have necessary tools to conduct tests.
But broker on lan side works properly and 3 cameras are connected as clients.
user: Scandinavium
password: Sc4ndi65_%!06
 
- MQTT broker is configured and running on RUT200.
  - Auth is enforced with:
      - User: scandinavium
      - Password: Sc4ndi65_%!06
  - Broker listens on 1883 
  - WAN static config is set:
      - IP 10.2.201.10
      - Mask 255.255.255.192
      - GW 10.2.201.1
      - DNS 62.88.135.35
  - No extra port-forward is needed unless there is another NAT/firewall device in front of the RUT200.
