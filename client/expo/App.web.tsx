import { useEffect } from 'react'
import { Pressable, SafeAreaView, StyleSheet, Text, View } from 'react-native'

const TARGET =
  process.env.EXPO_PUBLIC_WEB_URL?.trim() ||
  'http://localhost:8080'

/**
 * Expo web is a thin redirect to the canonical Vite web client. Keeping one web
 * application avoids maintaining two divergent DOM implementations. Native
 * Expo Go uses the WebView shell in App.tsx.
 */
export default function App() {
  useEffect(() => {
    if (typeof window !== 'undefined') {
      window.location.replace(TARGET)
    }
  }, [])

  return (
    <SafeAreaView style={styles.screen}>
      <View style={styles.card}>
        <Text style={styles.kicker}>ACCESSGRID AI</Text>
        <Text style={styles.title}>Opening the web workspace…</Text>
        <Text style={styles.copy}>
          If nothing happens, open the canonical web client directly.
        </Text>
        <Pressable
          style={styles.button}
          onPress={() => {
            if (typeof window !== 'undefined') window.location.assign(TARGET)
          }}
        >
          <Text style={styles.buttonText}>Open ACCESSGRID AI</Text>
        </Pressable>
        <Text style={styles.url}>{TARGET}</Text>
      </View>
    </SafeAreaView>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#f7f8f2', alignItems: 'center', justifyContent: 'center', padding: 24 },
  card: { maxWidth: 480, width: '100%', backgroundColor: '#fff', borderRadius: 20, padding: 26 },
  kicker: { color: '#216c6a', fontSize: 12, fontWeight: '800', letterSpacing: 1.4 },
  title: { marginTop: 8, color: '#173c3c', fontSize: 26, fontWeight: '800' },
  copy: { marginTop: 10, color: '#5c716d', fontSize: 14, lineHeight: 21 },
  button: { marginTop: 18, minHeight: 48, borderRadius: 12, backgroundColor: '#173c3c', alignItems: 'center', justifyContent: 'center' },
  buttonText: { color: '#fff', fontSize: 15, fontWeight: '700' },
  url: { marginTop: 14, color: '#7a8b86', fontSize: 12 },
})
