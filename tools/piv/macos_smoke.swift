// Native Security/CryptoTokenKit test. No pairing or policy changes.
// Invoke only after provisioning and explicitly choosing two certificate CNs.
import Foundation
import Security

enum SmokeError: Error { case failure(String) }

func identity(_ commonName: String) throws -> SecIdentity {
    var result: CFTypeRef?
    let query: [CFString: Any] = [kSecClass: kSecClassIdentity,
                                 kSecReturnRef: true, kSecMatchLimit: kSecMatchLimitAll]
    let status = SecItemCopyMatching(query as CFDictionary, &result)
    guard status == errSecSuccess, let identities = result as? [SecIdentity] else {
        throw SmokeError.failure("No identities: \(status)")
    }
    for item in identities {
        var certificate: SecCertificate?
        guard SecIdentityCopyCertificate(item, &certificate) == errSecSuccess,
              let certificate = certificate else { continue }
        var name: CFString?
        guard SecCertificateCopyCommonName(certificate, &name) == errSecSuccess,
              name as String? == commonName else { continue }
        var key: SecKey?
        guard SecIdentityCopyPrivateKey(item, &key) == errSecSuccess, let key = key,
              let attributes = SecKeyCopyAttributes(key) as? [CFString: Any],
              let token = attributes[kSecAttrTokenID] as? String,
              token.hasPrefix("com.apple.pivtoken") else { continue }
        return item
    }
    throw SmokeError.failure("No native PIV identity with CN \(commonName)")
}

func privateKey(_ item: SecIdentity) throws -> SecKey {
    var key: SecKey?
    let status = SecIdentityCopyPrivateKey(item, &key)
    guard status == errSecSuccess, let key = key else {
        throw SmokeError.failure("Private key lookup: \(status)")
    }
    return key
}

func check(_ condition: Bool, _ message: String) throws {
    if !condition { throw SmokeError.failure(message) }
}

guard CommandLine.arguments.count == 3 else {
    fputs("Usage: macos_smoke AUTH_CERT_CN KEY_MANAGEMENT_CERT_CN\n", stderr)
    exit(2)
}
do {
    let authKey = try privateKey(identity(CommandLine.arguments[1]))
    let encryptionKey = try privateKey(identity(CommandLine.arguments[2]))
    let message = Data("Pico FIDO native macOS login proof".utf8)
    var error: Unmanaged<CFError>?
    guard let signature = SecKeyCreateSignature(authKey, .ecdsaSignatureMessageX962SHA256,
                                                message as CFData, &error),
          let publicAuth = SecKeyCopyPublicKey(authKey) else {
        throw SmokeError.failure("9A signing failed: \(String(describing: error?.takeRetainedValue()))")
    }
    try check(SecKeyVerifySignature(publicAuth, .ecdsaSignatureMessageX962SHA256,
                                   message as CFData, signature, &error), "9A signature did not verify")
    print("PASS: native com.apple.pivtoken 9A P-256 signature")
    let parameters: [CFString: Any] = [kSecAttrKeyType: kSecAttrKeyTypeECSECPrimeRandom,
                                      kSecAttrKeySizeInBits: 256]
    guard let peerPrivate = SecKeyCreateRandomKey(parameters as CFDictionary, &error),
          let peerPublic = SecKeyCopyPublicKey(peerPrivate),
          let cardPublic = SecKeyCopyPublicKey(encryptionKey) else {
        throw SmokeError.failure("ECDH key creation failed")
    }
    let kdf: [CFString: Any] = [SecKeyKeyExchangeParameter.requestedSize.rawValue: 32,
                              SecKeyKeyExchangeParameter.sharedInfo.rawValue: Data()]
    guard let cardSecret = SecKeyCopyKeyExchangeResult(encryptionKey,
            .ecdhKeyExchangeStandardX963SHA256, peerPublic, kdf as CFDictionary, &error),
          let peerSecret = SecKeyCopyKeyExchangeResult(peerPrivate,
            .ecdhKeyExchangeStandardX963SHA256, cardPublic, kdf as CFDictionary, &error) else {
        throw SmokeError.failure("9D ECDH failed: \(String(describing: error?.takeRetainedValue()))")
    }
    try check(cardSecret as Data == peerSecret as Data, "9D ECDH secrets differ")
    print("PASS: native com.apple.pivtoken 9D P-256 ECDH")
} catch {
    fputs("FAIL: \(error)\n", stderr)
    exit(1)
}
