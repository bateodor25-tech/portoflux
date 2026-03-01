import { initializeApp } from 'firebase/app';
import { 
  getAuth, 
  sendPasswordResetEmail, 
  confirmPasswordReset, 
  verifyPasswordResetCode,
  signInWithEmailAndPassword,
  GoogleAuthProvider,
  signInWithPopup,
  signOut
} from 'firebase/auth';

const firebaseConfig = {
  apiKey: "AIzaSyCDAhvz6rEWCoMbrVQAaprkubYdI_99rjU",
  authDomain: "portoflux-1d3ec.firebaseapp.com",
  projectId: "portoflux-1d3ec",
  storageBucket: "portoflux-1d3ec.firebasestorage.app",
  messagingSenderId: "491342731673",
  appId: "1:491342731673:web:51587a65bd288718a9db08",
  measurementId: "G-PFN7DQSD27"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);

// Send password reset email
export const sendPasswordReset = async (email) => {
  try {
    // The user will first land on Firebase's page, then get redirected to this URL
    // We handle the redirect in AuthAction.jsx which then goes to ResetPassword.jsx
    const actionCodeSettings = {
      url: `${window.location.origin}/auth/action`,
      handleCodeInApp: false,
    };
    await sendPasswordResetEmail(auth, email, actionCodeSettings);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Verify reset code from URL
export const verifyResetCode = async (code) => {
  try {
    const email = await verifyPasswordResetCode(auth, code);
    return { success: true, email };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Confirm password reset
export const confirmReset = async (code, newPassword) => {
  try {
    await confirmPasswordReset(auth, code, newPassword);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Google Sign In
const googleProvider = new GoogleAuthProvider();
googleProvider.setCustomParameters({
  prompt: 'select_account'
});

export const signInWithGoogle = async () => {
  try {
    const result = await signInWithPopup(auth, googleProvider);
    const user = result.user;
    
    // Get the Firebase ID token
    const idToken = await user.getIdToken();
    
    return { 
      success: true, 
      user: {
        email: user.email,
        full_name: user.displayName,
        photo_url: user.photoURL,
        uid: user.uid,
      },
      idToken
    };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Sign out from Firebase
export const firebaseSignOut = async () => {
  try {
    await signOut(auth);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Sign in with email and password (used after password reset)
export const signInWithEmail = async (email, password) => {
  try {
    const result = await signInWithEmailAndPassword(auth, email, password);
    const user = result.user;
    const idToken = await user.getIdToken();
    
    return { 
      success: true, 
      user: {
        email: user.email,
        uid: user.uid,
      },
      idToken
    };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

export { app };
export default app;
