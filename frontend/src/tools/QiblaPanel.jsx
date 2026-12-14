import { useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";
import { withQuery } from "../shared/useSession";
import { compassRotation } from "./logic";
import { t } from "../shared/i18n";

export default function QiblaPanel({ config, onError }) {
  const [latitude, setLatitude] = useState("-6.2088");
  const [longitude, setLongitude] = useState("106.8456");
  const [data, setData] = useState(null);
  const [heading, setHeading] = useState(null);
  const [compassState, setCompassState] = useState("off");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const listener = useRef(null);

  async function calculate(event) {
    event?.preventDefault();
    setError("");
    try {
      const result = await apiRequest(withQuery("/utilities/qibla", { latitude, longitude }));
      setData(result);
    } catch (err) {
      setError(err.message);
      onError(err.message);
    }
  }

  function locate() {
    if (!navigator.geolocation) {
      setMessage(t("noGeolocationQibla", "This browser does not support geolocation."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(position.coords.latitude.toFixed(5));
        setLongitude(position.coords.longitude.toFixed(5));
        setMessage("Coordinates updated from this device.");
      },
      (positionError) => setMessage(t("locationUnavailableQibla", "Location unavailable: {error}", { error: positionError.message })),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  async function enableCompass() {
    setError("");
    try {
      if (typeof window.DeviceOrientationEvent === "undefined") {
        setMessage("This device does not expose orientation sensors.");
        return;
      }
      if (typeof window.DeviceOrientationEvent.requestPermission === "function") {
        const permission = await window.DeviceOrientationEvent.requestPermission();
        if (permission !== "granted") {
          setMessage(t("compassPermission", "Compass permission was not granted. The bearing below still works."));
          return;
        }
      }
      listener.current = (event) => {
        let value = null;
        if (typeof event.webkitCompassHeading === "number") value = event.webkitCompassHeading;
        else if (typeof event.alpha === "number") value = 360 - event.alpha;
        if (value != null && Number.isFinite(value)) setHeading((value + 360) % 360);
      };
      window.addEventListener("deviceorientationabsolute", listener.current, true);
      window.addEventListener("deviceorientation", listener.current, true);
      setCompassState("on");
    } catch (err) {
      setMessage(`Compass could not be enabled: ${err.message}`);
    }
  }

  useEffect(() => () => {
    if (listener.current) {
      window.removeEventListener("deviceorientationabsolute", listener.current, true);
      window.removeEventListener("deviceorientation", listener.current, true);
    }
  }, []);

  const bearing = data?.qibla?.bearing_degrees ?? 0;
  const needle = compassRotation(bearing - (heading ?? 0));
  const rotation = heading == null ? compassRotation(bearing) : needle;

  return (
    <div className="space-y-4">
      <section className="border border-dune-200 bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">{t("qiblaDirection", "Qibla direction")}</h2>
          <div className="flex gap-2">
            <button type="button" className="account-button" onClick={locate}>{t("useMyLocation", "Use my location")}</button>
            <button type="button" className="account-button" onClick={enableCompass} disabled={compassState === "on"}>
              {compassState === "on" ? t("compassActive", "Compass active") : t("enableCompass", "Enable compass")}
            </button>
          </div>
        </div>
        <form onSubmit={calculate} className="flex flex-wrap gap-2 text-sm">
          <label className="font-semibold">
            {t("latitude", "Latitude")}
            <input
              required value={latitude} onChange={(event) => setLatitude(event.target.value)}
              className="mt-1 block border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <label className="font-semibold">
            {t("longitude", "Longitude")}
            <input
              required value={longitude} onChange={(event) => setLongitude(event.target.value)}
              className="mt-1 block border border-dune-300 bg-white px-2 py-2 font-normal"
            />
          </label>
          <div className="flex items-end">
            <button type="submit" className="account-button account-primary">{t("calculateQibla", "Calculate qibla")}</button>
          </div>
        </form>
        {message && <p className="text-xs text-dune-600">{message}</p>}
        {error && <p role="alert" className="account-error">{error}</p>}
      </section>

      {data && (
        <section className="border border-dune-200 bg-white p-4 space-y-3">
          <div className="grid md:grid-cols-2 gap-4 items-center">
            <div className="mx-auto" style={{ width: 260, height: 260 }}>
              <div
                className="relative rounded-full border-4 border-islam-700"
                style={{ width: 260, height: 260, background: "radial-gradient(circle, #f8f5ec 0%, #e9e3d4 100%)" }}
                role="img"
                aria-label={t("qiblaBearing", "Qibla bearing {bearing} degrees", { bearing })}
              >
                {["N", "E", "S", "W"].map((label, index) => (
                  <span
                    key={label}
                    className="absolute text-sm font-bold text-islam-800"
                    style={{
                      left: "50%", top: "50%",
                      transform: `translate(-50%, -50%) rotate(${index * 90}deg) translateY(-110px) rotate(-${index * 90}deg)`,
                    }}
                  >
                    {label}
                  </span>
                ))}
                <div
                  className="absolute left-1/2 top-1/2"
                  style={{
                    width: 6, height: 200, marginLeft: -3, marginTop: -100,
                    transform: `rotate(${rotation}deg)`,
                    transformOrigin: "center center",
                    transition: "transform 0.2s ease-out",
                  }}
                >
                  <div className="mx-auto" style={{ width: 0, height: 0, borderLeft: "10px solid transparent", borderRight: "10px solid transparent", borderBottom: "26px solid #1b5e20" }} />
                  <div className="mx-auto bg-islam-700" style={{ width: 4, height: 150 }} />
                </div>
                <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 text-2xl">🕋</div>
              </div>
            </div>
            <div className="space-y-2 text-sm">
              <p className="text-3xl font-bold text-islam-800">{bearing}°</p>
              <p>{t("compassPoint", "Compass point: {point}", { point: data.qibla.compass_point })}</p>
              <p>{t("distanceKaaba", "Distance to the Kaaba: {distance} km", { distance: data.qibla.distance_km.toLocaleString() })}</p>
              <p className="text-dune-700">{t("coordinates", "Coordinates: {latitude}, {longitude}", { latitude: data.latitude, longitude: data.longitude })}</p>
              {heading != null && <p>Device heading: {Math.round(heading)}°. The needle shows the qibla relative to the device.</p>}
              {heading == null && <p className="text-dune-600">Enable the compass to make the needle relative to your device’s heading. Without a sensor the needle shows the absolute bearing.</p>}
              <p className="text-xs text-dune-600">{data.note}</p>
              <p className="text-xs text-dune-600">{config.qibla?.note}</p>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}