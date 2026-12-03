import { type ComponentType, useCallback, useEffect, useRef, useState } from 'react'
import {
  ActivityIndicator,
  BackHandler,
  Linking,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native'
import { SafeAreaProvider, useSafeAreaInsets } from 'react-native-safe-area-context'
import { StatusBar } from 'expo-status-bar'
import { WebView as RawWebView } from 'react-native-webview'
import type { WebViewNavigation } from 'react-native-webview'

// react-native-webview@14 currently resolves its prop intersection to `never`
// under React 19/RN 0.88 typings. Runtime props are fully supported; confine the
// cast to this single boundary and keep the callbacks explicitly typed below.
const WebView = RawWebView as unknown as ComponentType<any>
import AsyncStorage from '@react-native-async-storage/async-storage'

const URL_KEY = 'accessgrid:web-url'
const DEFAULT_URL =
  process.env.EXPO_PUBLIC_WEB_URL?.trim() ||
  (Platform.OS === 'android' ? 'http://10.0.2.2:8080' : 'http://localhost:8080')

function normalizeUrl(value: string): string {
  const trimmed = value.trim().replace(/\/+$/, '')
  if (!trimmed) return DEFAULT_URL
  return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`
}

function validUrl(value: string): boolean {
  try {
    const parsed = new URL(value)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

function ConnectionEditor({
  visible,
  current,
  onClose,
  onSave,
}: {
  visible: boolean
  current: string
  onClose: () => void
  onSave: (value: string) => void
}) {
  const insets = useSafeAreaInsets()
  const [draft, setDraft] = useState(current)
  const [error, setError] = useState('')

  useEffect(() => {
    if (visible) {
      setDraft(current)
      setError('')
    }
  }, [current, visible])

  const save = () => {
    const normalized = normalizeUrl(draft)
    if (!validUrl(normalized)) {
      setError('Enter a full http:// or https:// address that points to the ACCESSGRID web app.')
      return
    }
    onSave(normalized)
  }

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.modalBackdrop}>
        <View style={[styles.modalCard, { paddingBottom: Math.max(insets.bottom, 22) }]}>
          <Text style={styles.modalKicker}>EXPO CONNECTION</Text>
          <Text style={styles.modalTitle}>ACCESSGRID web address</Text>
          <Text style={styles.modalCopy}>
            The Expo app loads the full ACCESSGRID web application so cookies, CSRF, media upload, maps and live updates
            stay exactly the same. Use the deployed URL, or your computer’s LAN address while developing.
          </Text>
          <TextInput
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            placeholder="http://192.168.1.20:8080"
            placeholderTextColor="#7a8b86"
            value={draft}
            onChangeText={setDraft}
            style={styles.input}
          />
          {error ? <Text style={styles.errorText}>{error}</Text> : null}
          <Text style={styles.hint}>
            Android emulator: http://10.0.2.2:8080 · iOS simulator: http://localhost:8080 · physical phone: use the
            computer’s LAN IP and keep the web app reachable on your network.
          </Text>
          <View style={styles.modalActions}>
            <Pressable style={[styles.button, styles.secondaryButton]} onPress={onClose}>
              <Text style={styles.secondaryButtonText}>Cancel</Text>
            </Pressable>
            <Pressable style={styles.button} onPress={save}>
              <Text style={styles.buttonText}>Connect</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  )
}

function ExpoShell() {
  const insets = useSafeAreaInsets()
  const web = useRef<{ goBack: () => void } | null>(null)
  const [url, setUrl] = useState(normalizeUrl(DEFAULT_URL))
  const [hydrated, setHydrated] = useState(false)
  const [loading, setLoading] = useState(true)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [canGoBack, setCanGoBack] = useState(false)
  const [settings, setSettings] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    AsyncStorage.getItem(URL_KEY)
      .then(stored => {
        if (stored) setUrl(normalizeUrl(stored))
      })
      .catch(() => undefined)
      .finally(() => setHydrated(true))
  }, [])

  useEffect(() => {
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      if (settings) {
        setSettings(false)
        return true
      }
      if (canGoBack && web.current) {
        web.current.goBack()
        return true
      }
      return false
    })
    return () => subscription.remove()
  }, [canGoBack, settings])

  const saveUrl = useCallback(async (next: string) => {
    setSettings(false)
    setUrl(next)
    setError('')
    setLoading(true)
    setProgress(0)
    setReloadKey(key => key + 1)
    await AsyncStorage.setItem(URL_KEY, next).catch(() => undefined)
  }, [])

  const external = useCallback((target: string) => {
    Linking.openURL(target).catch(() => undefined)
  }, [])

  const shouldLoad = useCallback(
    (request: WebViewNavigation) => {
      const target = request.url
      if (!target || target === 'about:blank' || target.startsWith('data:') || target.startsWith('blob:')) {
        return true
      }
      try {
        const next = new URL(target)
        const base = new URL(url)
        if (next.origin === base.origin) return true
        if (['tel:', 'mailto:', 'sms:'].includes(next.protocol)) {
          external(target)
          return false
        }
        external(target)
        return false
      } catch {
        return true
      }
    },
    [external, url],
  )

  if (!hydrated) {
    return (
      <View style={[styles.loading, { paddingTop: insets.top }]}>
        <ActivityIndicator size="large" color="#216c6a" />
        <Text style={styles.loadingTitle}>ACCESSGRID AI</Text>
        <Text style={styles.loadingCopy}>Preparing the civic workspace…</Text>
      </View>
    )
  }

  return (
    <View style={styles.root}>
      <StatusBar style="dark" />
      <View style={{ height: insets.top, backgroundColor: '#f7f8f2' }} />
      {error ? (
        <View style={[styles.errorScreen, { paddingBottom: insets.bottom + 20 }]}>
          <View style={styles.brandMark}>
            <Text style={styles.brandGlyph}>AG</Text>
          </View>
          <Text style={styles.errorKicker}>CONNECTION NEEDED</Text>
          <Text style={styles.errorTitle}>The civic workspace is not reachable.</Text>
          <Text style={styles.errorCopy}>{error}</Text>
          <Text style={styles.errorUrl} numberOfLines={2}>
            {url}
          </Text>
          <Pressable
            style={styles.button}
            onPress={() => {
              setError('')
              setLoading(true)
              setReloadKey(key => key + 1)
            }}
          >
            <Text style={styles.buttonText}>Try again</Text>
          </Pressable>
          <Pressable style={[styles.button, styles.secondaryButton]} onPress={() => setSettings(true)}>
            <Text style={styles.secondaryButtonText}>Change web address</Text>
          </Pressable>
          <Text style={styles.hint}>
            Start the web client with the backend running, or set EXPO_PUBLIC_WEB_URL to the deployed frontend URL.
          </Text>
        </View>
      ) : (
        <>
          <WebView
            key={`${url}-${reloadKey}`}
            ref={web}
            source={{ uri: url }}
            originWhitelist={['http://*', 'https://*']}
            javaScriptEnabled
            domStorageEnabled
            sharedCookiesEnabled
            thirdPartyCookiesEnabled
            allowsInlineMediaPlayback
            mediaPlaybackRequiresUserAction={false}
            geolocationEnabled
            setSupportMultipleWindows={false}
            mixedContentMode="never"
            pullToRefreshEnabled={false}
            onShouldStartLoadWithRequest={shouldLoad}
            onLoadStart={() => {
              setError('')
              setLoading(true)
              setProgress(0)
            }}
            onLoadProgress={({ nativeEvent }: { nativeEvent: { progress: number } }) => setProgress(nativeEvent.progress)}
            onLoadEnd={() => setLoading(false)}
            onNavigationStateChange={(state: { canGoBack: boolean }) => setCanGoBack(state.canGoBack)}
            onError={({ nativeEvent }: { nativeEvent: { description?: string } }) => {
              setLoading(false)
              setError(
                nativeEvent.description ||
                  'Check that the web app and backend are running and that this device can reach the address.',
              )
            }}
            onHttpError={({ nativeEvent }: { nativeEvent: { statusCode: number } }) => {
              if (nativeEvent.statusCode >= 500) {
                setError(`The web app returned HTTP ${nativeEvent.statusCode}.`)
              }
            }}
            style={styles.web}
          />
          {loading && (
            <View style={[styles.loadingOverlay, { paddingTop: insets.top }]} pointerEvents="none">
              <View style={styles.loadingCard}>
                <ActivityIndicator size="small" color="#216c6a" />
                <Text style={styles.loadingText}>
                  {progress > 0 ? `Opening civic workspace… ${Math.round(progress * 100)}%` : 'Opening civic workspace…'}
                </Text>
              </View>
            </View>
          )}
          <View style={[styles.floating, { bottom: insets.bottom + 18 }]}>
            {canGoBack ? (
              <Pressable style={styles.floatingButton} onPress={() => web.current?.goBack()} accessibilityLabel="Go back">
                <Text style={styles.floatingGlyph}>‹</Text>
              </Pressable>
            ) : null}
            <Pressable
              style={styles.floatingButton}
              onPress={() => {
                setLoading(true)
                setReloadKey(key => key + 1)
              }}
              accessibilityLabel="Reload civic workspace"
            >
              <Text style={styles.floatingGlyph}>↻</Text>
            </Pressable>
            <Pressable
              style={styles.floatingButton}
              onPress={() => setSettings(true)}
              accessibilityLabel="Change web address"
            >
              <Text style={styles.floatingGlyph}>⚙</Text>
            </Pressable>
          </View>
        </>
      )}
      <ConnectionEditor visible={settings} current={url} onClose={() => setSettings(false)} onSave={saveUrl} />
    </View>
  )
}

export default function App() {
  return (
    <SafeAreaProvider>
      <ExpoShell />
    </SafeAreaProvider>
  )
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#f7f8f2' },
  web: { flex: 1, backgroundColor: '#f7f8f2' },
  loading: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#f7f8f2',
    paddingHorizontal: 28,
  },
  loadingTitle: {
    marginTop: 18,
    fontSize: 22,
    fontWeight: '800',
    letterSpacing: -0.6,
    color: '#173c3c',
  },
  loadingCopy: { marginTop: 6, fontSize: 14, color: '#5c716d', textAlign: 'center' },
  loadingOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    alignItems: 'center',
    justifyContent: 'flex-start',
    paddingHorizontal: 20,
  },
  loadingCard: {
    marginTop: 84,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#d9e3dc',
    backgroundColor: 'rgba(255,255,255,0.96)',
    paddingHorizontal: 16,
    paddingVertical: 12,
    shadowColor: '#173c3c',
    shadowOpacity: 0.12,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 8 },
  },
  loadingText: { color: '#3d5550', fontSize: 13, fontWeight: '600' },
  floating: { position: 'absolute', right: 14, flexDirection: 'row', gap: 8 },
  floatingButton: {
    width: 42,
    height: 42,
    borderRadius: 21,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(23,60,60,0.94)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.24)',
    shadowColor: '#0b1d1a',
    shadowOpacity: 0.2,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 5 },
  },
  floatingGlyph: { color: '#ffffff', fontSize: 20, fontWeight: '700', lineHeight: 22 },
  errorScreen: {
    flex: 1,
    justifyContent: 'center',
    paddingHorizontal: 28,
    backgroundColor: '#f7f8f2',
  },
  brandMark: {
    width: 52,
    height: 52,
    borderRadius: 15,
    backgroundColor: '#173c3c',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 22,
  },
  brandGlyph: { color: '#ffffff', fontWeight: '800', fontSize: 17, letterSpacing: -0.5 },
  errorKicker: { color: '#216c6a', fontSize: 12, fontWeight: '800', letterSpacing: 1.4 },
  errorTitle: {
    marginTop: 8,
    color: '#173c3c',
    fontSize: 27,
    fontWeight: '800',
    letterSpacing: -0.8,
    lineHeight: 32,
  },
  errorCopy: { marginTop: 10, color: '#5c716d', fontSize: 14, lineHeight: 21 },
  errorUrl: { marginTop: 14, color: '#7a8b86', fontSize: 12, fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }) },
  button: {
    marginTop: 14,
    minHeight: 48,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#173c3c',
    paddingHorizontal: 18,
  },
  buttonText: { color: '#ffffff', fontWeight: '700', fontSize: 15 },
  secondaryButton: { backgroundColor: '#ffffff', borderWidth: 1, borderColor: '#cfdcd3' },
  secondaryButtonText: { color: '#173c3c', fontWeight: '700', fontSize: 15 },
  hint: { marginTop: 14, color: '#7a8b86', fontSize: 12, lineHeight: 18 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(8, 27, 24, 0.48)',
    justifyContent: 'flex-end',
  },
  modalCard: {
    backgroundColor: '#ffffff',
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    paddingHorizontal: 24,
    paddingTop: 26,
  },
  modalKicker: { color: '#216c6a', fontSize: 11, fontWeight: '800', letterSpacing: 1.3 },
  modalTitle: { marginTop: 6, fontSize: 22, fontWeight: '800', color: '#173c3c', letterSpacing: -0.5 },
  modalCopy: { marginTop: 8, fontSize: 13, lineHeight: 20, color: '#5c716d' },
  input: {
    marginTop: 16,
    minHeight: 48,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#cfdcd3',
    backgroundColor: '#f7f8f2',
    paddingHorizontal: 14,
    color: '#173c3c',
    fontSize: 15,
  },
  errorText: { marginTop: 8, fontSize: 12, color: '#a3354a', fontWeight: '600' },
  modalActions: { flexDirection: 'row', gap: 10, marginTop: 18 },
})
